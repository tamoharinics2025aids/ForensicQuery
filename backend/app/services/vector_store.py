"""Persistent ChromaDB vector store with cached embeddings (all-MiniLM-L6-v2)."""
import hashlib
import json
import sqlite3
import threading
from typing import Optional

from ..config import settings
from .chunker import ChunkRecord

COLLECTION_NAME = "forensic_evidence_chunks"

_lock = threading.Lock()
_chroma_client = None
_collection = None
_embedder = None
_embedder_error: Optional[str] = None
_embedder_backend: str = "uninitialized"


def _init_cache_db() -> sqlite3.Connection:
    settings.ensure_dirs()
    conn = sqlite3.connect(str(settings.EMBEDDING_CACHE_PATH), check_same_thread=False)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS embedding_cache (
            cache_key TEXT PRIMARY KEY,
            model TEXT NOT NULL,
            vector_json TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def _get_embedder():
    """
    Lazy-load all-MiniLM-L6-v2 embeddings:
    1. Prefer sentence-transformers (PyTorch) if installed.
    2. Otherwise use Chroma's bundled ONNXMiniLM_L6_V2 (exact same all-MiniLM-L6-v2
       384-dim model running on onnxruntime — avoids Windows MAX_PATH torch wheel issues).
    """
    global _embedder, _embedder_error, _embedder_backend
    if _embedder is not None:
        return _embedder
    with _lock:
        if _embedder is not None:
            return _embedder
        # Primary: sentence-transformers
        try:
            from sentence_transformers import SentenceTransformer

            st_model = SentenceTransformer(settings.EMBEDDING_MODEL)
            _embedder = lambda texts: st_model.encode(texts, normalize_embeddings=True).tolist()
            _embedder_error = None
            _embedder_backend = f"sentence-transformers:{settings.EMBEDDING_MODEL}"
            return _embedder
        except Exception as st_exc:
            # Secondary: direct ONNX Runtime all-MiniLM-L6-v2 (same 384-dim model, works across all tokenizers versions)
            try:
                from pathlib import Path
                import numpy as np
                import onnxruntime as ort
                import tokenizers

                onnx_dir = Path.home() / ".cache" / "chroma" / "onnx_models" / "all-MiniLM-L6-v2" / "onnx"
                if not (onnx_dir / "model.onnx").is_file():
                    # Let Chroma download the official 79MB ONNX archive once if absent
                    from chromadb.utils import embedding_functions

                    ef = embedding_functions.ONNXMiniLM_L6_V2()
                    try:
                        ef._download_model_if_not_exists()
                    except Exception:
                        pass

                tok = tokenizers.Tokenizer.from_file(str(onnx_dir / "tokenizer.json"))
                if hasattr(tok, "compile"):
                    tok = tok.compile()
                sess = ort.InferenceSession(str(onnx_dir / "model.onnx"), providers=["CPUExecutionProvider"])
                max_len = 256

                def _onnx_encode(texts: list[str]) -> list[list[float]]:
                    if not texts:
                        return []
                    all_vecs: list[list[float]] = []
                    batch_size = 32
                    for start in range(0, len(texts), batch_size):
                        batch = texts[start : start + batch_size]
                        encoded = [tok.encode(t or "") for t in batch]
                        seq_len = min(max_len, max((len(e.ids) for e in encoded), default=1))
                        seq_len = max(1, seq_len)

                        input_ids = np.zeros((len(batch), seq_len), dtype=np.int64)
                        attention_mask = np.zeros((len(batch), seq_len), dtype=np.int64)
                        token_type_ids = np.zeros((len(batch), seq_len), dtype=np.int64)
                        for i, e in enumerate(encoded):
                            n = min(len(e.ids), seq_len)
                            if n > 0:
                                input_ids[i, :n] = e.ids[:n]
                                attention_mask[i, :n] = e.attention_mask[:n]
                                if e.type_ids:
                                    token_type_ids[i, :n] = e.type_ids[:n]

                        outputs = sess.run(
                            None,
                            {
                                "input_ids": input_ids,
                                "attention_mask": attention_mask,
                                "token_type_ids": token_type_ids,
                            },
                        )[0]
                        # Mean pooling over valid tokens
                        mask_exp = np.expand_dims(attention_mask, -1).astype(np.float32)
                        summed = np.sum(outputs * mask_exp, axis=1)
                        counts = np.clip(mask_exp.sum(axis=1), a_min=1e-9, a_max=None)
                        pooled = summed / counts
                        norms = np.clip(np.linalg.norm(pooled, axis=1, keepdims=True), a_min=1e-12, a_max=None)
                        normalized = pooled / norms
                        all_vecs.extend(normalized.tolist())
                    return all_vecs

                _embedder = _onnx_encode
                _embedder_error = None
                _embedder_backend = "onnxruntime:all-MiniLM-L6-v2"
                return _embedder
            except Exception as onnx_exc:
                _embedder_error = f"sentence-transformers: {st_exc} | onnx: {onnx_exc}"
                _embedder_backend = "unavailable"
                raise RuntimeError(
                    f"Embedding model '{settings.EMBEDDING_MODEL}' failed to load: {_embedder_error}"
                ) from onnx_exc


def _get_collection():
    global _chroma_client, _collection
    if _collection is not None:
        return _collection
    with _lock:
        if _collection is not None:
            return _collection
        import chromadb

        settings.ensure_dirs()
        _chroma_client = chromadb.PersistentClient(path=str(settings.CHROMA_DIR))
        _collection = _chroma_client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
        return _collection


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Compute embeddings using persistent SHA-256 SQLite cache for speed across restarts."""
    if not texts:
        return []

    model_name = settings.EMBEDDING_MODEL
    conn = _init_cache_db()
    results: list[Optional[list[float]]] = [None] * len(texts)
    missing_indices: list[int] = []
    missing_texts: list[str] = []
    keys: list[str] = []

    try:
        for i, text in enumerate(texts):
            key = hashlib.sha256(f"{model_name}::{text}".encode("utf-8")).hexdigest()
            keys.append(key)
            row = conn.execute(
                "SELECT vector_json FROM embedding_cache WHERE cache_key = ?", (key,)
            ).fetchone()
            if row:
                results[i] = json.loads(row[0])
            else:
                missing_indices.append(i)
                missing_texts.append(text)

        if missing_texts:
            encode_fn = _get_embedder()
            vectors = encode_fn(missing_texts)
            to_insert = []
            for idx, vec in zip(missing_indices, vectors):
                results[idx] = vec
                to_insert.append((keys[idx], model_name, json.dumps(vec)))
            conn.executemany(
                "INSERT OR REPLACE INTO embedding_cache (cache_key, model, vector_json) VALUES (?, ?, ?)",
                to_insert,
            )
            conn.commit()
    finally:
        conn.close()

    return [r for r in results if r is not None]


def upsert_chunks(chunks: list[ChunkRecord]) -> None:
    """Embed and store chunks in ChromaDB with strict case_id metadata."""
    if not chunks:
        return
    collection = _get_collection()
    texts = [c.text for c in chunks]
    embeddings = embed_texts(texts)
    ids = [c.id for c in chunks]
    metadatas = [
        {
            "case_id": c.case_id,
            "document_id": c.document_id,
            "document_name": c.document_name,
            "page_number": int(c.page_number),
            "page_label": c.page_label,
            "char_start": int(c.char_start),
            "char_end": int(c.char_end),
            "category": c.category,
            "detected_date": c.detected_date or "",
            "detected_time": c.detected_time or "",
        }
        for c in chunks
    ]
    collection.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=texts,
        metadatas=metadatas,
    )


def query_case_chunks(case_id: str, query_text: str, top_k: int = 8) -> list[dict]:
    """
    Strictly isolated semantic search filtered by case_id.
    Returns list of dicts with chunk_id, text, metadata, semantic_score (0..1).
    """
    collection = _get_collection()
    query_vec = embed_texts([query_text])[0]
    res = collection.query(
        query_embeddings=[query_vec],
        n_results=max(1, top_k),
        where={"case_id": case_id},
        include=["documents", "metadatas", "distances"],
    )

    ids = (res.get("ids") or [[]])[0]
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    dists = (res.get("distances") or [[]])[0]

    hits = []
    for cid, doc_text, meta, dist in zip(ids, docs, metas, dists):
        # Safety belt: double-check case isolation even after Chroma filter
        if not meta or meta.get("case_id") != case_id:
            continue
        # With hnsw:space=cosine, distance in [0, 2]; similarity = 1 - distance
        similarity = max(0.0, min(1.0, 1.0 - float(dist)))
        hits.append(
            {
                "chunk_id": cid,
                "text": doc_text,
                "metadata": meta,
                "semantic_score": round(similarity, 4),
            }
        )
    return hits


def delete_document_chunks(document_id: str) -> None:
    try:
        collection = _get_collection()
        collection.delete(where={"document_id": document_id})
    except Exception:
        pass


def delete_case_chunks(case_id: str) -> None:
    try:
        collection = _get_collection()
        collection.delete(where={"case_id": case_id})
    except Exception:
        pass


def get_vector_db_status() -> dict:
    try:
        col = _get_collection()
        count = col.count()
        return {
            "status": "ok",
            "collection": COLLECTION_NAME,
            "total_chunks": count,
            "embedding_model": settings.EMBEDDING_MODEL,
            "embedder_backend": _embedder_backend,
            "embedder_error": _embedder_error,
        }
    except Exception as exc:
        return {
            "status": "error",
            "error": str(exc),
            "embedding_model": settings.EMBEDDING_MODEL,
        }
