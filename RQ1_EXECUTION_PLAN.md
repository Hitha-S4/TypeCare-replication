# TypeCare RQ1 Complete Execution Plan

## Research question

**RQ1 — Replication:** Does TypeCare reproduce the improvements in Python type-inference
performance reported in the original TypeCare paper?

This plan reproduces **TypeCare's post-processing pipeline**. We use the authors' baseline
predictions from the released artifacts; we do not retrain TypeT5, TIGER, or TypeGen.
Those models are inputs to TypeCare, not the system being replicated.

## Definition of complete

RQ1 is complete only when we have:

- rerun the TypeCare example;
- downloaded and verified the released predictions, datasets, and author outputs;
- backed up the authors' `data/`, `output/`, and similarity-model files;
- retrained TypeCare's similarity models from the available datasets;
- rerun Pyright pre-analysis for TypeT5, TIGER, and TypeGen;
- rerun TypeCare analysis for all three models;
- captured exact and base Top-1, Top-3, and Top-5 metrics;
- compared our results with both the paper and the authors' supplied outputs;
- recorded sample counts, skipped instances, versions, commands, and deviations;
- performed a meaningful rerun-stability check; and
- written the RQ1 conclusion and evidence table.

## Execution environment

Use Docker because the repository documents an Apple Silicon/Pyright compatibility issue.
Build from the host repository directory, not from `/home/TypeCare`:

```bash
cd /Users/hitha/Documents/SEM-1/SE-520/TypeCare

docker build --no-cache --platform=linux/amd64 -t typecare .
mkdir -p rq1-results
docker run -it --name typecare-rq1 --platform=linux/amd64 \
  -v "$PWD/rq1-results:/home/TypeCare/rq1-results" \
  typecare
```

The container filesystem is otherwise ephemeral. Save logs, backups, inventories, and
comparison tables under `/home/TypeCare/rq1-results`. Resume the same container later with:

```bash
docker start -ai typecare-rq1
```

Inside the container, use `/home/TypeCare` as the working directory:

```bash
cd /home/TypeCare
. "$HOME/.cargo/env"
pip install libcst==0.4.2
pip install pyright
python --version
pyright --version
```

Record the environment:

```bash
uname -a
python --version
pyright --version
pip freeze > environment-pip-freeze.txt
```

For long-running Pyright and training commands, use `tmux` if available or run them with
logs redirected into `/home/TypeCare/rq1-results`. If the AMD64 build fails or full
pre-analysis is unacceptably slow under Apple Silicon emulation, move the same procedure
to a Linux lab machine or cloud VM rather than treating a partial local run as RQ1.

## Phase 1: smoke-test the repository

Run the small example before touching the full artifacts:

```bash
python -m pre_analysis.run --tool=example 2>&1 | tee example-pre-analysis.log
python -m analysis.run --tool=example 2>&1 | tee example-analysis.log
```

Verify that:

- the example completes without an exception;
- results are created below `data/Example`;
- TypeCare moves the correct `int` candidate from rank 3 to rank 1; and
- the result is preserved in the presentation evidence.

## Phase 2: obtain and inventory the supplied artifacts

Download and extract the authors' precomputed files:

```bash
wget https://github.com/kupl/TypeCare/releases/download/v1.0.2/pre_computed.tar.zst
tar -I 'zstd -T8' -xvf pre_computed.tar.zst
```

Verify the following categories:

```bash
find prediction -type f | sort
find data -type f | head
find output -type f | sort
find prediction/typesim_model -type f | sort
```

Required prediction files:

```text
prediction/TypeT5/transformed_result.json
prediction/Tiger/transformed_result.json
prediction/TypeGen/transformed_result.json
```

Required model files:

```text
prediction/typesim_model/random_forest_model.pkl
prediction/typesim_model/ret_random_forest_model.pkl
prediction/typesim_model/many_random_forest_model.pkl
prediction/typesim_model/many_ret_random_forest_model.pkl
```

Record prediction counts:

```bash
python - <<'PY'
import json
from pathlib import Path

for name in ("TypeT5", "Tiger", "TypeGen"):
    path = Path("prediction") / name / "transformed_result.json"
    with path.open() as f:
        print(f"{path}: {len(json.load(f))} entries")
PY
```

## Phase 3: establish the authors' supplied-output baseline

Run the supplied outputs before overwriting anything:

```bash
python -m analysis.run --evaluate 2>&1 | tee authors-evaluation.log
```

Save the printed:

- main table;
- function-signature table;
- parameter/return table; and
- categorized table.

This is the comparison baseline, not the final fresh replication.

The README reports these target main-table values:

| Model | Baseline Exact T1 | Baseline Exact T3 | Baseline Exact T5 | TypeCare Exact T1 | TypeCare Exact T3 | TypeCare Exact T5 |
|---|---:|---:|---:|---:|---:|---:|
| TypeT5 | 71.4% | 77.2% | 78.9% | 80.9% | 82.9% | 83.5% |
| Tiger | 67.8% | 78.0% | 80.2% | 78.1% | 83.7% | 85.0% |
| TypeGen | 65.4% | 73.4% | 75.0% | 73.6% | 79.0% | 80.1% |

Also record the reported Base metrics from the README.

## Phase 4: back up all author artifacts

Do this before retraining or rerunning analysis. The runs overwrite files.

```bash
mkdir -p author-artifacts-backup
cp -a data author-artifacts-backup/data
cp -a output author-artifacts-backup/output
cp -a prediction/typesim_model author-artifacts-backup/typesim_model
cp -a author-artifacts-backup /home/TypeCare/rq1-results/
```

Verify the backup:

```bash
find author-artifacts-backup -type f | sort | head -50
```

Never compare the fresh run against files that have already been overwritten.

## Phase 5: download the benchmark datasets

Download the datasets used for training and evaluation:

```bash
hf download --repo-type dataset marinelay/TypeCare-Datasets --local-dir .
tar -I 'zstd -T8' -xvf BetterTypes4Py.tar.zst
tar -I 'zstd -T8' -xvf ManyTypes4Py.tar.zst
```

Verify:

```bash
test -d BetterTypes4Py/repos/train
test -d BetterTypes4Py/repos/test
test -d ManyTypes4Py/repos
```

The TypeT5 evaluation uses `BetterTypes4Py/repos/test`. The Tiger and TypeGen paths use
`ManyTypes4Py/repos`.

## Phase 6: retrain TypeCare similarity models

The model files are not optional for a fresh TypeCare rerun.

### Required source fixes before training

The released training scripts contain path/output bugs that must be patched before running
them. Record these as patches applied to the authors' code in the replication report.

In `train_model/train.py`:

```python
# Save models where the rest of TypeCare loads them.
with open(MODEL_SAVE_PATH / name, "wb") as f:
    pickle.dump(clf, f)

# Use Path objects for repository paths.
test_repo_path = Path("BetterTypes4Py") / "repos" / "test"

# Save the test parquet where it is subsequently read.
test_datas.to_parquet(DATA_SAVE_PATH / "test_data.parquet", index=False)
```

In `train_model/train_many4types.py`:

```python
with open(MODEL_SAVE_PATH / name, "wb") as f:
    pickle.dump(clf, f)
```

Apply the equivalent edits without changing the model configuration or random seed.
The ManyTypes4Py training script currently trains from BetterTypes4Py repositories; preserve
that behavior and document it as an implementation finding rather than silently correcting it.

Also inspect the fixed-depth path expression around `file.split('/')[8:]` in
`train_model/train_many4types.py`. If the extracted dataset layout differs, validate and
correct the path mapping before training, then record the layout and change.

### Additional training gotchas

1. In `train_model/train.py`, `retrain_model = False`. Existing model files cause the
   script to load the author model rather than retrain it.
2. Move the backed-up author models out of the active model directory before retraining.
3. `n_jobs=16` is hardcoded in both training scripts. Change it to the available CPU count
   before running, or use a controlled container CPU allocation.
4. Keep the random seed 42 unchanged for comparability.

Move active author models aside:

```bash
mkdir -p author-models-active-backup
mv prediction/typesim_model/*.pkl author-models-active-backup/
```

Before training, adjust the worker count in:

- `train_model/train.py`
- `train_model/train_many4types.py`

Make sure the patched scripts are the files actually executed:

```bash
python -m py_compile train_model/train.py train_model/train_many4types.py
```

Then run the appropriate training commands:

```bash
python -m train_model.train
python -m train_model.train_many4types
```

Verify all four fresh files exist:

```bash
ls -lh prediction/typesim_model/*.pkl
```

Do not continue until the active files are fresh and their timestamps are later than the
backup files.

## Phase 7: rerun Pyright pre-analysis

This is mandatory for a complete replication. The supplied `data/` results are not enough.

```bash
python -m pre_analysis.run --tool=typet5 2>&1 | tee fresh-typet5-pre-analysis.log
python -m pre_analysis.run --tool=tiger 2>&1 | tee fresh-tiger-pre-analysis.log
python -m pre_analysis.run --tool=typegen 2>&1 | tee fresh-typegen-pre-analysis.log
```

The preprocessing stage:

1. loads each model's transformed predictions;
2. modifies target function annotations;
3. runs Pyright for each candidate;
4. writes `removed.json` and `modified_*.json`;
5. records correctness in `info.json`; and
6. restores the original source file after processing.

Check that each data tree contains fresh files and that the source repositories remain
unchanged. Store the pre-analysis logs and a fresh artifact inventory under
`/home/TypeCare/rq1-results`.

## Phase 8: rerun TypeCare analysis

Run each model separately first so failures are isolated:

```bash
python -m analysis.run --tool=typet5 2>&1 | tee fresh-typet5-analysis.log
python -m analysis.run --tool=tiger 2>&1 | tee fresh-tiger-analysis.log
python -m analysis.run --tool=typegen 2>&1 | tee fresh-typegen-analysis.log
```

Expected output files:

```text
output/typet5_result.pkl
output/tiger_result.pkl
output/typegen_result.pkl
```

Then print the combined tables:

```bash
python -m analysis.run --evaluate 2>&1 | tee fresh-evaluation.log
```

The analysis uses the enabled TypeCare behavior in `run/rerank.py`:

```python
STATIC_ANALYSIS = True
CONTEXT_SCORE = True
CONTEXT_CANDIDATE = True
```

Do not change these flags for RQ1. They represent the full TypeCare configuration.

## Phase 9: validate completeness and avoid silent-skipping errors

The repository skips missing paths with `continue`, so a successful command does not prove
that the full benchmark was evaluated.

Record:

- prediction entries per model;
- data directories expected;
- data directories actually evaluated;
- missing `info.json` files;
- missing `removed.json` files;
- missing `modified_*.json` files;
- number of successfully evaluated problems;
- number of skipped problems; and
- number of generated augmented candidates.

Compare these counts between the author run and fresh run. Any difference must be explained.

## Phase 10: meaningful stability check

Running `--evaluate` twice only reloads the same pickle files and is not a useful stability
test.

Instead, after the first fresh analysis:

```bash
cp output/typet5_result.pkl /tmp/typet5-result-run-1.pkl
python -m analysis.run --tool=typet5 2>&1 | tee fresh-typet5-analysis-run-2.log
cp output/typet5_result.pkl /tmp/typet5-result-run-2.pkl
cmp /tmp/typet5-result-run-1.pkl /tmp/typet5-result-run-2.pkl
```

If binary pickle comparison differs, compare the printed evaluation tables and per-problem
rank records instead. Explain any difference caused by timing, multiprocessing order, or
serialization.

Repeat for Tiger and TypeGen if practical.

## Phase 11: compare results

Create one table with:

- paper result;
- authors' supplied-output result;
- fresh rerun result;
- absolute difference in percentage points; and
- explanation for each material difference.

Use the same metrics as the paper:

- Exact Top-1, Top-3, Top-5;
- Base Top-1, Top-3, Top-5;
- function-signature metrics;
- parameter metrics;
- return-type metrics; and
- category metrics where available.

Do not claim exact reproduction if the evaluated sample set differs.

## Phase 12: statistical support

Create one row per evaluated prediction problem containing:

- baseline rank;
- TypeCare rank;
- baseline and TypeCare Top-1 success;
- baseline and TypeCare Top-3 success;
- baseline and TypeCare Top-5 success;
- reciprocal-rank change;
- improved/preserved/worsened label.

Report:

- absolute percentage-point improvement;
- number and percentage improved;
- number and percentage unchanged;
- number and percentage worsened;
- paired McNemar test for Top-k success;
- bootstrap confidence intervals for accuracy differences; and
- Wilcoxon signed-rank test for reciprocal-rank changes, if appropriate.

Use prediction problems as the sampling unit, not individual candidate types.

## Phase 13: RQ1 conclusion

Answer RQ1 directly:

> TypeCare [did/did not] reproduce the reported improvement. On [dataset/model],
> Exact Top-1 changed from [x]% to [y]%, a [z]-percentage-point change. The result
> [agrees/differs] from the paper by [d] points. The main explanation is [artifact,
> dependency, dataset, or implementation difference].

Separate:

- evidence from the supplied author artifacts;
- evidence from your fresh rerun; and
- limitations caused by not retraining the baseline models.

## Presentation responsibilities

For the team presentation, use this RQ1 material as your portion of the shared Design and
Evaluation slides:

1. Problem: TypeCare replication question.
2. Design: prediction → Pyright → reranking/augmentation → Top-k evaluation.
3. Evaluation: paper, author artifact, and fresh rerun comparison.
4. Status: completed phases, remaining risks, and deviations.

Tell the team that `STATIC_ANALYSIS`, `CONTEXT_SCORE`, and `CONTEXT_CANDIDATE` are existing
configuration switches that may help with RQ2 ablation design.

## Final evidence checklist

- [ ] Docker build and architecture recorded.
- [ ] Persistent Docker volume configured and tested.
- [ ] Example logs saved.
- [ ] Author evaluation saved.
- [ ] Dataset and prediction inventories saved.
- [ ] Author `data/`, `output/`, and models backed up.
- [ ] Training-script path/output patches recorded.
- [ ] Fresh models generated and verified.
- [ ] All three pre-analysis runs completed.
- [ ] All three analysis runs completed.
- [ ] Fresh evaluation saved.
- [ ] Sample and skip counts reported.
- [ ] Stability check completed.
- [ ] Paper comparison table completed.
- [ ] Statistical analysis completed.
- [ ] RQ1 conclusion written.
- [ ] Presentation evidence prepared.
