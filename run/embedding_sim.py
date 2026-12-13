"""
RQ4: Learned embedding similarity for usage context comparison.

Replaces the hand-crafted Jaccard set-intersection ctx_sim feature in make_data.py
with cosine similarity of CodeBERT embeddings. The model is loaded lazily and
embeddings are cached by text key to avoid redundant inference.
"""

import numpy as np

_tokenizer = None
_model = None
_device = None
_embed_cache: dict = {}

MODEL_NAME = "microsoft/codebert-base"


def _get_model():
    global _tokenizer, _model, _device
    if _model is not None:
        return _tokenizer, _model, _device

    import torch
    from transformers import AutoTokenizer, AutoModel

    _tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    _model = AutoModel.from_pretrained(MODEL_NAME)

    if torch.backends.mps.is_available():
        _device = torch.device("mps")
    elif torch.cuda.is_available():
        _device = torch.device("cuda")
    else:
        _device = torch.device("cpu")

    _model = _model.to(_device)
    _model.eval()
    return _tokenizer, _model, _device


def ctx_to_text(usage_ctx) -> str:
    """Serialize a frozenset of CtxInfo objects to a short text string."""
    parts = []
    for ctx_info in sorted(usage_ctx, key=lambda x: (x.parent_type or "", str(x.info) or "")):
        if ctx_info.info is not None:
            parts.append(f"{ctx_info.parent_type}:{ctx_info.info}")
    return " ".join(parts) if parts else "[empty]"


def _embed(text: str) -> np.ndarray:
    if text in _embed_cache:
        return _embed_cache[text]

    import torch

    tokenizer, model, device = _get_model()
    with torch.no_grad():
        inputs = tokenizer(
            text, return_tensors="pt", truncation=True, max_length=128, padding=True
        )
        inputs = {k: v.to(device) for k, v in inputs.items()}
        outputs = model(**inputs)
        emb = outputs.last_hidden_state.mean(dim=1).squeeze().cpu().numpy()
        norm = np.linalg.norm(emb)
        emb = emb / (norm + 1e-9)

    _embed_cache[text] = emb
    return emb


def embedding_ctx_sim(usage_ctx, cand_usage_ctx) -> float:
    """Return cosine similarity in [-1, 1] between two usage context frozensets."""
    if len(usage_ctx) == 0 or len(cand_usage_ctx) == 0:
        return -1.0
    text1 = ctx_to_text(usage_ctx)
    text2 = ctx_to_text(cand_usage_ctx)
    emb1 = _embed(text1)
    emb2 = _embed(text2)
    return float(np.dot(emb1, emb2))


def cache_size() -> int:
    return len(_embed_cache)
