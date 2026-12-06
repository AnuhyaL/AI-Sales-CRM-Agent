"""RAG knowledge base: extraction -> chunking -> embeddings -> FAISS -> grounded answers."""
import hashlib
import io
import logging
import re
import threading
from functools import lru_cache

import faiss
import numpy as np
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Document, DocumentChunk
from app.services.llm import llm_available, text_completion

logger = logging.getLogger(__name__)
settings = get_settings()

NOT_FOUND = "I couldn't find this information in the uploaded company documents."
HASH_DIM = 512
_STOPWORDS = set("a an and are as at be by can do does for from how i if in is it its of on or our the this to was "
                 "we what when where which who why will with you your".split())


# ---------------- Embeddings ----------------
class HashEmbedder:
    """Dependency-free fallback: hashed unigram+bigram bag-of-words (lexical, not semantic)."""
    name = "hash"
    dim = HASH_DIM

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype="float32")
        for row, text in enumerate(texts):
            tokens = [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOPWORDS]
            grams = tokens + [f"{a} {b}" for a, b in zip(tokens, tokens[1:])]
            for g in grams:
                h = int(hashlib.md5(g.encode()).hexdigest(), 16)
                out[row, h % self.dim] += 1.0 if (h >> 64) % 2 else -1.0
        return _normalize(out)


class FastEmbedder:
    name = "fastembed"

    def __init__(self, model_name: str, cache_dir: str):
        from fastembed import TextEmbedding
        self.model = TextEmbedding(model_name=model_name, cache_dir=cache_dir)
        self.dim = len(next(iter(self.model.embed(["dimension probe"]))))

    def embed(self, texts: list[str]) -> np.ndarray:
        return _normalize(np.array(list(self.model.embed(texts)), dtype="float32"))


def _normalize(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (m / norms).astype("float32")


@lru_cache
def get_embedder():
    if settings.embedding_provider == "fastembed":
        try:
            return FastEmbedder(settings.embedding_model, settings.embedding_cache_dir)
        except Exception:
            logger.exception("fastembed unavailable; falling back to hash embeddings")
    return HashEmbedder()


# ---------------- Document extraction & chunking ----------------
ALLOWED_TYPES = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".csv": "text/csv",
}


def extract_pages(filename: str, data: bytes) -> list[tuple[int | None, str]]:
    ext = "." + filename.rsplit(".", 1)[-1].lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        return [(i + 1, (page.extract_text() or "").strip()) for i, page in enumerate(reader.pages)]
    text = data.decode("utf-8", errors="replace")
    return [(None, text)]


def chunk_pages(pages: list[tuple[int | None, str]]) -> list[tuple[int | None, str]]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=settings.rag_chunk_size, chunk_overlap=settings.rag_chunk_overlap)
    chunks = []
    for page, text in pages:
        text = re.sub(r"[ \t]+", " ", text)
        for piece in splitter.split_text(text):
            if len(piece.strip()) >= 20:
                chunks.append((page, piece.strip()))
    return chunks


# ---------------- Vector index (FAISS) ----------------
class VectorIndex:
    """In-process FAISS inner-product index over normalized vectors, keyed by chunk id.

    Embeddings are persisted in document_chunks.embedding, so the index can be rebuilt on startup
    without re-embedding.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._index = None
        self._dim = None

    def rebuild(self, db: Session) -> int:
        embedder = get_embedder()
        rows = list(db.execute(select(DocumentChunk.id, DocumentChunk.content, DocumentChunk.embedding)))
        ids, vecs, stale = [], [], []
        for cid, content, blob in rows:
            vec = np.frombuffer(blob, dtype="float32") if blob else np.array([], dtype="float32")
            if vec.shape[0] != embedder.dim:
                stale.append((cid, content))
                continue
            ids.append(cid)
            vecs.append(vec)
        if stale:  # embedding model changed: re-embed affected chunks
            new = embedder.embed([c for _, c in stale])
            for (cid, _), vec in zip(stale, new):
                db.get(DocumentChunk, cid).embedding = vec.tobytes()
                ids.append(cid)
                vecs.append(vec)
            db.commit()
        index = faiss.IndexIDMap2(faiss.IndexFlatIP(embedder.dim))
        if vecs:
            index.add_with_ids(np.vstack(vecs).astype("float32"), np.array(ids, dtype="int64"))
        with self._lock:
            self._index, self._dim = index, embedder.dim
        return len(ids)

    def add(self, ids: list[int], vectors: np.ndarray) -> None:
        with self._lock:
            if self._index is None or self._dim != vectors.shape[1]:
                self._index = faiss.IndexIDMap2(faiss.IndexFlatIP(vectors.shape[1]))
                self._dim = vectors.shape[1]
            self._index.add_with_ids(vectors.astype("float32"), np.array(ids, dtype="int64"))

    def remove(self, ids: list[int]) -> None:
        with self._lock:
            if self._index is not None and ids:
                self._index.remove_ids(np.array(ids, dtype="int64"))

    def search(self, vector: np.ndarray, k: int) -> list[tuple[int, float]]:
        with self._lock:
            if self._index is None or self._index.ntotal == 0:
                return []
            scores, ids = self._index.search(vector.reshape(1, -1).astype("float32"), min(k, self._index.ntotal))
        return [(int(i), float(s)) for i, s in zip(ids[0], scores[0]) if i != -1]


vector_index = VectorIndex()


# ---------------- Ingestion & retrieval ----------------
def ingest_document(db: Session, doc: Document, data: bytes) -> Document:
    try:
        pages = extract_pages(doc.filename, data)
        chunks = chunk_pages(pages)
        if not chunks:
            raise ValueError("No extractable text found (scanned PDFs need OCR before upload).")
        vectors = get_embedder().embed([c for _, c in chunks])
        rows = []
        for idx, ((page, content), vec) in enumerate(zip(chunks, vectors)):
            row = DocumentChunk(document_id=doc.id, chunk_index=idx, content=content, page=page, embedding=vec.tobytes())
            db.add(row)
            rows.append(row)
        db.flush()
        doc.chunk_count, doc.status, doc.error = len(rows), "ready", None
        db.commit()
        vector_index.add([r.id for r in rows], vectors)
    except Exception as exc:
        db.rollback()
        logger.exception("Document ingestion failed for %s", doc.filename)
        doc = db.get(Document, doc.id)
        doc.status, doc.error = "failed", str(exc)[:500]
        db.commit()
    return doc


def retrieve(db: Session, query: str, k: int | None = None) -> list[dict]:
    k = k or settings.rag_top_k
    vec = get_embedder().embed([query])[0]
    hits = vector_index.search(vec, k)
    if not hits:
        return []
    chunks = {c.id: c for c in db.scalars(select(DocumentChunk).where(DocumentChunk.id.in_([i for i, _ in hits])))}
    results = []
    for cid, score in hits:
        chunk = chunks.get(cid)
        if chunk is None:
            continue
        results.append({
            "document_id": chunk.document_id, "filename": chunk.document.filename, "chunk_index": chunk.chunk_index,
            "page": chunk.page, "score": round(score, 4), "content": chunk.content,
            "excerpt": chunk.content[:300] + ("…" if len(chunk.content) > 300 else ""),
        })
    return results


def min_score() -> float:
    # Hash embeddings are lexical and produce lower similarities than semantic models
    return settings.rag_min_score if get_embedder().name == "fastembed" else 0.12


def answer_question(db: Session, question: str, k: int | None = None) -> dict:
    hits = retrieve(db, question, k)
    relevant = [h for h in hits if h["score"] >= min_score()]
    sources = [{key: h[key] for key in ("document_id", "filename", "chunk_index", "page", "score", "excerpt")} for h in relevant]
    if not relevant:
        return {"answer": NOT_FOUND, "found": False, "sources": [], "method": "retrieval"}

    if not llm_available():
        best = relevant[0]
        return {"answer": f"Most relevant information from {best['filename']}:\n\n{best['content']}",
                "found": True, "sources": sources, "method": "extractive"}

    context = "\n\n".join(f"[Source {i + 1}: {h['filename']}]\n{h['content']}" for i, h in enumerate(relevant))
    prompt = (
        "You are a company knowledge assistant for a sales team. Answer the question using ONLY the context below.\n"
        f"If the context does not contain the answer, reply exactly: \"{NOT_FOUND}\"\n"
        "Cite sources as [Source N]. Be concise and factual; do not add prices, features or policies not in the context.\n\n"
        f"Context:\n{context}\n\nQuestion: {question}\nAnswer:"
    )
    try:
        answer = text_completion(prompt)
    except Exception:
        logger.exception("RAG LLM call failed")
        best = relevant[0]
        return {"answer": f"(AI unavailable) Most relevant excerpt from {best['filename']}:\n\n{best['content']}",
                "found": True, "sources": sources, "method": "extractive"}
    found = NOT_FOUND.lower()[:40] not in answer.lower()
    return {"answer": answer, "found": found, "sources": sources if found else [], "method": "llm"}
