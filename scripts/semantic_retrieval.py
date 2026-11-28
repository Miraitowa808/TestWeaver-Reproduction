"""A1: semantic closest-test retrieval.

TestWeaver's ``find_closest_test`` selects the candidate test that executes a
control-dependency line of the target line, ordered by how close that line is
to the target (innermost conditional first, then file order).  The candidate
pool ``Cond(l_t) ∩ Exec(T)`` is already semantically filtered, but the
*ordering* is syntactic.  This module keeps the same pool and replaces the
ordering with cosine similarity between sentence embeddings:

    target text    = target line + its controlling condition lines
    candidate text = the candidate test's source code

Embeddings are cached by ``sha256(model + text)`` so repeated runs over the
same project are cheap.  The cache is a single ``.npz`` rewritten after each
batch; it is safe to delete at any time.

Environment variables
---------------------
TESTWEAVER_EMBED_MODEL
    sentence-transformers model name (default: all-MiniLM-L6-v2).
TESTWEAVER_EMBED_CACHE
    cache directory (default: ``scripts/.embedding_cache``).
TESTWEAVER_EMBED_DEBUG
    set to ``1`` to print the similarity of every candidate.
HF_ENDPOINT
    set to ``https://hf-mirror.com`` when huggingface.co is unreachable.
"""

import atexit
import hashlib
import os
import threading
from pathlib import Path

import numpy as np

from get_conditional_line import get_conditional_lines

_DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
_MODEL_NAME = os.environ.get("TESTWEAVER_EMBED_MODEL", _DEFAULT_MODEL)
_CACHE_DIR = Path(os.environ.get(
    "TESTWEAVER_EMBED_CACHE",
    Path(__file__).resolve().parent / ".embedding_cache",
))
_DEBUG = os.environ.get("TESTWEAVER_EMBED_DEBUG", "") == "1"

_model = None
_cache = None
_dirty = 0
_lock = threading.Lock()
_FLUSH_EVERY = 512


@atexit.register
def _flush_at_exit():
    if _dirty:
        _save_cache()


def _cache_key(text: str) -> str:
    return hashlib.sha256(
        (_MODEL_NAME + "\x00" + text).encode("utf-8")
    ).hexdigest()


def _load_cache() -> dict:
    global _cache
    if _cache is None:
        _cache = {}
        path = _CACHE_DIR / "embeddings.npz"
        if path.exists():
            with np.load(path, allow_pickle=False) as data:
                for key in data.files:
                    _cache[key] = data[key].astype(np.float32)
    return _cache


def _save_cache() -> None:
    global _dirty
    with _lock:
        if not _cache:
            return
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path = _CACHE_DIR / "embeddings.npz"
        tmp = _CACHE_DIR / "embeddings.tmp.npz"
        np.savez_compressed(tmp, **_cache)
        os.replace(tmp, path)
        _dirty = 0


def _get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(_MODEL_NAME, device="cpu")
    return _model


def embed_texts(texts):
    """Return L2-normalised embeddings for ``texts`` (order preserved)."""
    cache = _load_cache()
    unique = list(dict.fromkeys(texts))
    missing = [t for t in unique if _cache_key(t) not in cache]
    if missing:
        vectors = _get_model().encode(
            missing,
            batch_size=32,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        global _dirty
        for text, vector in zip(missing, vectors):
            cache[_cache_key(text)] = np.asarray(vector, dtype=np.float32)
            _dirty += 1
        if _dirty >= _FLUSH_EVERY:
            _save_cache()
    return np.stack([cache[_cache_key(t)] for t in texts])


def target_text(python_code: str, target_line: int, condition_lines) -> str:
    """Text describing what the target line needs to be executed."""
    lines = python_code.split("\n")
    picked = []
    for lineno in sorted(set([target_line]) | set(condition_lines)):
        if 1 <= lineno <= len(lines):
            picked.append(lines[lineno - 1].strip())
    return "\n".join(picked)


def candidate_text(item: dict) -> str:
    """Text used to embed one candidate test."""
    return (item.get("test") or "").strip()


def _executes_any(item: dict, condition_lines) -> bool:
    executed = item.get("executed_lines") or set()
    return any(line in executed for line in condition_lines)


def find_closest_test_semantic(result_execute, target_line, python_code):
    """Semantic counterpart of ``data_utils.find_closest_test``.

    Same candidate pool and same fallback; only the ranking changes.
    Returns the selected test source code, or ``None``.
    """
    condition = get_conditional_lines(python_code, target_line)
    print(f"[A1] controlling lines for {target_line}: {condition}")

    pool = [item for item in result_execute
            if _executes_any(item, condition) and candidate_text(item)]
    if not pool:
        # No test executes a controlling line: identical to the upstream
        # fallback (random pick).  data_utils seeds np.random at import time.
        if not result_execute:
            return None
        print(f"[A1] empty candidate pool for line {target_line}, random fallback")
        return result_execute[np.random.randint(0, len(result_execute))]["test"]

    if len(pool) == 1:
        print(f"[A1] single candidate for line {target_line}")
        return pool[0]["test"]

    query = target_text(python_code, target_line, condition)
    texts = [query] + [candidate_text(item) for item in pool]
    embeddings = embed_texts(texts)
    scores = embeddings[1:] @ embeddings[0]  # cosine (vectors are normalised)

    best = int(np.argmax(scores))
    if _DEBUG:
        for item, score in sorted(zip(pool, scores), key=lambda p: -p[1]):
            print(f"[A1] score={score:.4f} test={candidate_text(item)[:60]!r}")
    print(f"[A1] picked candidate {best}/{len(pool)} (score={scores[best]:.4f})")
    return pool[best]["test"]
