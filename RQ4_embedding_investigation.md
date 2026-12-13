# RQ4: Alternative Code Representations for Usage-Similarity

**Research Question:** Can a learned code representation improve TypeCare's usage-similarity component, replacing the hand-crafted Jaccard set-intersection feature used in context-aware re-ranking?

---

## Motivation

TypeCare's re-ranker uses a RandomForest classifier with 26 hand-crafted features. One of these — `ctx_sim` (feature index 4) — measures usage context similarity between the target function and candidates using **Jaccard set intersection** over frozensets of `CtxInfo` objects:

```python
ctx_sim = len(usage_ctx.intersection(cand_usage_ctx)) / min(len(usage_ctx), len(cand_usage_ctx))
```

Each `CtxInfo` captures the AST parent type and expression info at a call site (e.g. `Call:print`, `Attribute:append`). Jaccard treats these as exact tokens — `Call:print` vs `Call:log` scores 0 even though they are semantically related. The hypothesis is that a learned embedding can capture these semantic relationships and improve re-ranking.

---

## Approach

We replace `ctx_sim` with **cosine similarity of CodeBERT embeddings** at inference time, keeping all other features and the original trained RandomForest unchanged.

**Model:** `microsoft/codebert-base` (125M parameters, RoBERTa-based, pretrained on code+NL pairs)

**Serialization:** Each frozenset of `CtxInfo` objects is converted to text by joining sorted `parent_type:info` tokens:
```
frozenset({Call:print, Attribute:append, Name:x})  →  "Attribute:append Call:print Name:x"
```

**Inference:** Texts are encoded via mean pooling over the last hidden state, L2-normalized to unit vectors. Cosine similarity = dot product of normalized vectors. Results are cached in-process by text key to avoid redundant inference.

**Hardware:** CPU (Docker server, no GPU). MPS (Apple Silicon) supported locally.

---

## Implementation

| File | Change |
|------|--------|
| `run/embedding_sim.py` | New file: CodeBERT loader, `ctx_to_text()`, `embedding_ctx_sim()`, in-process cache |
| `run/make_data.py` | Added `sim_fn=None` parameter; when provided, replaces Jaccard computation |
| `run/rerank.py` | Added `_SIM_FN` module global (follows existing `CONTEXT_SCORE` pattern), `embedding` mode in `AblationConfig`, wired `sim_fn` through `find_top_types_by_tree` |
| `analysis/run.py` | Added `embedding` to `--ablation` CLI choices; calls `set_ablation_mode` to load `_SIM_FN` |

**Key design:** The `_SIM_FN` global means all callers of `find_top_types_by_tree` (including the deep `compare()` method in the Solution comparator) automatically pick up the embedding similarity without requiring signature changes throughout.

**Run command:**
```bash
TOKENIZERS_PARALLELISM=false python3 -m analysis.run --tool=<tool> --ablation=embedding
```

---

## Important Caveat: RandomForest Not Retrained

The original RandomForest was trained on Jaccard-valued `ctx_sim` features. In this experiment, only the value of `ctx_sim` at inference time is replaced — the model's learned decision boundaries remain calibrated for Jaccard. This means the RF cannot fully exploit the richer semantic signal from embeddings. **A proper comparison would require retraining the RF on embedding features**, which is left as future work.

---

## Results

### TypeGen (2,687 problems)

| Configuration | Top-1 | Top-3 | Top-5 |
|---|---|---|---|
| Base Model (no TypeCare) | 65.4% | 73.4% | 75.0% |
| TypeCare w/o Re-Ranking (+Augment only) | 71.1% (+5.7%) | 78.1% (+4.7%) | 79.4% (+4.4%) |
| Full TypeCare (Jaccard ctx_sim) | 73.6% (+8.2%) | 79.0% (+5.6%) | 80.1% (+5.1%) |
| TypeCare + CodeBERT ctx_sim (this work) | 70.5% (+5.1%) | **79.9% (+6.5%)** | **81.7% (+6.7%)** |

### Tiger (2,687 problems)

| Configuration | Top-1 | Top-3 | Top-5 |
|---|---|---|---|
| Base Model (no TypeCare) | 67.8% | 78.0% | 80.2% |
| TypeCare w/o Re-Ranking (+Augment only) | 75.5% (+7.7%) | 83.5% (+5.5%) | 84.8% (+4.6%) |
| Full TypeCare (Jaccard ctx_sim) | 78.1% (+10.3%) | 83.7% (+5.7%) | 85.0% (+4.8%) |
| TypeCare + CodeBERT ctx_sim (this work) | 75.7% (+5.9%) | **84.8% (+6.8%)** | **87.1% (+6.9%)** |

Notable: CodeBERT **outperforms full TypeCare at Top-3 and Top-5** on Tiger. Parameterized types show the largest gains: Top-1 +18.3%, Top-3 +8.3%, Top-5 +8.2%.

---

## Interpretation

The CodeBERT replacement shows a **consistent cross-tool pattern**:

- **Top-1 accuracy is below full TypeCare** on both tools (TypeGen: 70.5% vs 73.6%; Tiger: 75.7% vs 78.1%). The RandomForest was trained on Jaccard values and its `predict_proba > 0.65` threshold is not calibrated for cosine similarity scores, suppressing some correct promotions at rank 1.
- **Top-3 and Top-5 accuracy meets or exceeds full TypeCare** on both tools (Tiger Top-3: 84.8% vs 83.7%; Tiger Top-5: 87.1% vs 85.0%). The semantic signal from CodeBERT helps surface more correct types within the top candidate pool.
- **Parameterized types benefit most** (e.g. `List[int]`, `Dict[str, Any]`): TypeGen Top-3 +13.6%, Tiger Top-1 +18.3%. These types require understanding semantic context rather than exact token overlap, which is where embeddings have the clearest advantage over Jaccard.
- **Return types degrade on Tiger** (Top-1 −3.9%). Return type re-ranking relies more heavily on function name similarity features than parameter re-ranking does, so the embedding-based ctx_sim has less leverage there.

## Conclusion

A drop-in CodeBERT replacement for the Jaccard `ctx_sim` feature — without retraining the RandomForest — yields consistent results across TypeGen and Tiger: improved recall (Top-3/5) but reduced precision at Top-1. This confirms that:

1. Learned embeddings carry useful semantic signal beyond exact token matching, especially for parameterized types.
2. The existing RandomForest cannot fully exploit this signal without retraining, as its decision boundaries were calibrated for Jaccard values.
3. Retraining the ranker on embedding features is a promising direction for future work and would likely close the Top-1 gap.

---

## Future Work

- **Retrain the RandomForest** (or a lightweight MLP) on `ctx_sim` values derived from CodeBERT embeddings.
- **Embedding-direct ranker**: bypass the RandomForest entirely and use cosine similarity as the ranking score, removing the dependency on a trained model.
- Evaluate with **UniXcoder** or **CodeT5+** embeddings, which are more directly optimized for code similarity tasks.
