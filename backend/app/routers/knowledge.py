import hashlib
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Document, DocumentChunk, User
from app.schemas import DocumentOut, RAGAnswer, RAGQuery
from app.security import ai_rate_limit, get_current_user, require_roles
from app.services.rag import ALLOWED_TYPES, answer_question, get_embedder, ingest_document, retrieve, vector_index

router = APIRouter(prefix="/api/knowledge", tags=["knowledge base (RAG)"])
settings = get_settings()
DOC_TYPES = ("catalog", "brochure", "pricing", "faq", "general")


def _validate_file(filename: str, data: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail=f"Unsupported file type. Allowed: {', '.join(ALLOWED_TYPES)}")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.max_upload_mb} MB limit")
    if not data:
        raise HTTPException(status_code=400, detail="File is empty")
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise HTTPException(status_code=415, detail="File content is not a valid PDF")
    if ext != ".pdf":
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(status_code=415, detail="Text files must be UTF-8 encoded")
    return ext


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return list(db.scalars(select(Document).order_by(Document.created_at.desc())))


@router.post("/documents", response_model=DocumentOut, status_code=201)
async def upload_document(file: UploadFile = File(...), doc_type: str = Form("general"),
                          db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "manager"))):
    if doc_type not in DOC_TYPES:
        raise HTTPException(status_code=422, detail=f"doc_type must be one of {DOC_TYPES}")
    data = await file.read()
    safe_name = re.sub(r"[^A-Za-z0-9._ -]", "_", Path(file.filename or "upload").name)[:200]
    ext = _validate_file(safe_name, data)
    digest = hashlib.sha256(data).hexdigest()
    if db.scalar(select(Document).where(Document.sha256 == digest)):
        raise HTTPException(status_code=409, detail="This document has already been uploaded")

    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored = upload_dir / f"{uuid.uuid4().hex}{ext}"  # never trust client filenames for storage paths
    stored.write_bytes(data)

    doc = Document(filename=safe_name, stored_path=str(stored), content_type=ALLOWED_TYPES[ext], doc_type=doc_type,
                   size_bytes=len(data), sha256=digest, status="processing", uploaded_by_id=user.id)
    db.add(doc)
    db.commit()
    return ingest_document(db, doc, data)


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: int, confirm: bool = False, db: Session = Depends(get_db),
                    _: User = Depends(require_roles("admin", "manager"))):
    if not confirm:
        raise HTTPException(status_code=400, detail="Deletion requires confirm=true")
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    chunk_ids = list(db.scalars(select(DocumentChunk.id).where(DocumentChunk.document_id == doc.id)))
    Path(doc.stored_path).unlink(missing_ok=True)
    db.delete(doc)
    db.commit()
    vector_index.remove(chunk_ids)


@router.post("/ask", response_model=RAGAnswer)
def ask(payload: RAGQuery, db: Session = Depends(get_db), _: User = Depends(ai_rate_limit)):
    return answer_question(db, payload.question, payload.top_k)


@router.post("/search")
def search(payload: RAGQuery, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return {"results": retrieve(db, payload.question, payload.top_k), "embedding_provider": get_embedder().name}
