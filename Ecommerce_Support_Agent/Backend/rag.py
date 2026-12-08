import os
import re
import numpy as np
from openai import OpenAI
from dotenv import load_dotenv

try:
    import faiss
except ImportError:
    faiss = None

load_dotenv()

FAQ_PATH = "Backend/Data/FAQ_Questions.txt"
EMBED_MODEL = "text-embedding-3-small"

_openai_client = OpenAI()
_cache = {"mtime": None, "chunks": [], "index": None}


def _embed_texts(texts: list[str]) -> np.ndarray:
    res = _openai_client.embeddings.create(model=EMBED_MODEL, input=texts)
    vecs = np.array([d.embedding for d in res.data], dtype="float32")
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return vecs / norms


def _ensure_index():
    if not os.path.exists(FAQ_PATH):
        return False

    mtime = os.path.getmtime(FAQ_PATH)
    if _cache["mtime"] == mtime and _cache["chunks"]:
        return True

    with open(FAQ_PATH, "r", encoding="utf-8") as f:
        content = f.read().strip()

    chunks = [c.strip() for c in re.split(r"\n\s*\n", content) if c.strip()]
    _cache["chunks"] = chunks
    _cache["mtime"] = mtime
    _cache["index"] = None

    if faiss is not None and chunks:
        vecs = _embed_texts(chunks)
        index = faiss.IndexFlatIP(vecs.shape[1])
        index.add(vecs)
        _cache["index"] = index

    return bool(chunks)


def search_faq_semantic(query: str = "", top_k: int = 4) -> str:
    """Retrieves the most semantically relevant FAQ chunks using FAISS + text-embedding-3-small."""
    if not _ensure_index():
        return "FAQ document not found."

    chunks = _cache["chunks"]
    if not query.strip() or len(chunks) <= top_k:
        return "\n\n".join(chunks)

    if _cache["index"] is not None:
        q_vec = _embed_texts([query])
        _, indices = _cache["index"].search(q_vec, min(top_k, len(chunks)))
        matched = [chunks[i] for i in indices[0] if 0 <= i < len(chunks)]
        return "\n\n".join(matched)

    # Fallback if faiss-cpu is not installed
    keywords = {w.lower() for w in re.findall(r"\w+", query) if len(w) > 3}
    scored = sorted(
        chunks,
        key=lambda c: sum(1 for k in keywords if k in c.lower()),
        reverse=True,
    )
    return "\n\n".join(scored[:top_k])