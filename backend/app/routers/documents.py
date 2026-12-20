"""Document upload, processing status, SHA-256 integrity check, page view, and deletion."""
from pathlib import Path
import re
import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..auth import get_accessible_case, get_current_user
from ..config import settings
from ..database import get_db
from ..models import Chunk, Document, DocumentPage, User
from ..schemas import DocumentOut
from ..services.audit import log_audit
from ..services.chunker import chunk_pages
from ..services.extractor import compute_sha256, detect_file_type, extract_document
from ..services.vector_store import delete_document_chunks, upsert_chunks

router = APIRouter(prefix="/api/cases/{case_id}/documents", tags=["documents"])

MAX_FILE_BYTES = 25 * 1024 * 1024  # 25 MB per file
VALID_CATEGORIES = {"report", "statement", "log", "email", "notes", "other"}


def _safe_filename(name: str) -> str:
    clean = Path(name).name
    return re.sub(r"[^a-zA-Z0-9._-]", "_", clean) or "document"


def _doc_out(d: Document) -> DocumentOut:
    return DocumentOut(
        id=d.id,
        case_id=d.case_id,
        original_name=d.original_name,
        file_type=d.file_type,
        category=d.category,
        file_size=d.file_size,
        sha256=d.sha256,
        page_count=d.page_count,
        chunk_count=d.chunk_count,
        status=d.status,
        error_message=d.error_message,
        uploaded_by=d.uploaded_by,
        uploaded_at=d.uploaded_at.isoformat(),
    )


def _guess_category(filename: str) -> str:
    low = filename.lower()
    if any(k in low for k in ("report", "incident")):
        return "report"
    if any(k in low for k in ("witness", "statement", "interview")):
        return "statement"
    if any(k in low for k in ("log", "access", "badge", ".csv")):
        return "log"
    if any(k in low for k in ("email", "mail", "message", "thread")):
        return "email"
    if any(k in low for k in ("note", "memo")):
        return "notes"
    return "other"


@router.get("", response_model=list[DocumentOut])
def list_documents(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_accessible_case(case_id, user, db)
    docs = db.query(Document).filter(Document.case_id == case_id).order_by(Document.uploaded_at.desc()).all()
    return [_doc_out(d) for d in docs]


@router.post("/upload", response_model=DocumentOut)
async def upload_document(
    case_id: str,
    file: UploadFile = File(...),
    category: str = Form("auto"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = get_accessible_case(case_id, user, db, require_write=True)
    orig_name = Path(file.filename or "upload").name
    file_type = detect_file_type(orig_name)
    if file_type == "unsupported":
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type for '{orig_name}'. Supported: PDF, DOCX, TXT, CSV, JSON, PNG, JPG.",
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail=f"File '{orig_name}' is empty.")
    if len(raw_bytes) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail=f"File '{orig_name}' exceeds 25 MB limit.")

    cat = category.lower().strip()
    if cat == "auto" or cat not in VALID_CATEGORIES:
        cat = _guess_category(orig_name)

    dest_dir = settings.UPLOAD_DIR / case.id
    dest_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex[:8]}_{_safe_filename(orig_name)}"
    dest_path = dest_dir / stored_name
    dest_path.write_bytes(raw_bytes)
    sha256 = compute_sha256(dest_path)

    doc = Document(
        case_id=case.id,
        filename=stored_name,
        original_name=orig_name,
        file_type=file_type,
        category=cat,
        file_path=str(dest_path),
        file_size=len(raw_bytes),
        sha256=sha256,
        status="uploading",
        uploaded_by=user.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    # Process stages sequentially with honest error capture
    try:
        doc.status = "extracting"
        db.commit()
        pages = extract_document(dest_path, file_type)
        doc.page_count = len(pages)

        for p in pages:
            db.add(
                DocumentPage(
                    document_id=doc.id,
                    case_id=case.id,
                    page_number=p.page_number,
                    page_label=p.page_label,
                    text=p.text,
                )
            )
        db.commit()

        doc.status = "chunking"
        db.commit()
        chunk_records = chunk_pages(
            pages=pages,
            case_id=case.id,
            document_id=doc.id,
            document_name=orig_name,
            category=cat,
        )
        for c in chunk_records:
            db.add(
                Chunk(
                    id=c.id,
                    case_id=c.case_id,
                    document_id=c.document_id,
                    document_name=c.document_name,
                    page_number=c.page_number,
                    page_label=c.page_label,
                    char_start=c.char_start,
                    char_end=c.char_end,
                    text=c.text,
                    detected_date=c.detected_date,
                    detected_time=c.detected_time,
                    category=c.category,
                )
            )
        db.commit()

        doc.status = "embedding"
        db.commit()
        upsert_chunks(chunk_records)

        doc.chunk_count = len(chunk_records)
        doc.status = "ready"
        doc.error_message = None
        db.commit()
        db.refresh(doc)

        log_audit(
            db,
            action="document_upload",
            details=f"Uploaded & indexed '{orig_name}' ({doc.page_count} pages, {doc.chunk_count} chunks, SHA256:{sha256[:12]}...)",
            user=user,
            case_id=case.id,
        )
    except Exception as exc:
        doc.status = "failed"
        doc.error_message = str(exc)
        db.commit()
        db.refresh(doc)
        log_audit(
            db,
            action="document_upload_failed",
            details=f"Failed processing '{orig_name}': {exc}",
            user=user,
            case_id=case.id,
        )

    return _doc_out(doc)


@router.get("/{document_id}/verify-integrity")
def verify_integrity(
    case_id: str,
    document_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_accessible_case(case_id, user, db)
    doc = db.query(Document).filter(Document.id == document_id, Document.case_id == case_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    path = Path(doc.file_path)
    if not path.is_file():
        return {
            "document_id": doc.id,
            "document_name": doc.original_name,
            "status": "missing_file",
            "match": False,
            "stored_sha256": doc.sha256,
            "computed_sha256": None,
            "message": "Original file not found on disk!",
        }
    computed = compute_sha256(path)
    match = computed == doc.sha256
    log_audit(
        db,
        action="integrity_check",
        details=f"SHA-256 verify '{doc.original_name}': {'MATCH' if match else 'MISMATCH'}",
        user=user,
        case_id=case_id,
    )
    return {
        "document_id": doc.id,
        "document_name": doc.original_name,
        "status": "match" if match else "mismatch",
        "match": match,
        "stored_sha256": doc.sha256,
        "computed_sha256": computed,
        "message": (
            "Integrity verified: SHA-256 matches stored fingerprint."
            if match
            else "WARNING: Integrity mismatch! Stored file differs from original SHA-256 hash."
        ),
    }


@router.get("/{document_id}/page/{page_number}")
def get_document_page(
    case_id: str,
    document_id: str,
    page_number: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_accessible_case(case_id, user, db)
    doc = db.query(Document).filter(Document.id == document_id, Document.case_id == case_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    page = (
        db.query(DocumentPage)
        .filter(
            DocumentPage.document_id == document_id,
            DocumentPage.case_id == case_id,
            DocumentPage.page_number == page_number,
        )
        .first()
    )
    if not page:
        raise HTTPException(status_code=404, detail="Requested page not found.")
    return {
        "document_id": doc.id,
        "document_name": doc.original_name,
        "file_type": doc.file_type,
        "category": doc.category,
        "sha256": doc.sha256,
        "uploaded_at": doc.uploaded_at.isoformat(),
        "page_number": page.page_number,
        "page_label": page.page_label,
        "page_count": doc.page_count,
        "text": page.text,
    }


@router.get("/{document_id}/download")
def download_original_document(
    case_id: str,
    document_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_accessible_case(case_id, user, db)
    doc = db.query(Document).filter(Document.id == document_id, Document.case_id == case_id).first()
    if not doc or not Path(doc.file_path).is_file():
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(path=doc.file_path, filename=doc.original_name)


@router.delete("/{document_id}")
def delete_document(
    case_id: str,
    document_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_accessible_case(case_id, user, db, require_write=True)
    if user.role == "reviewer":
        raise HTTPException(status_code=403, detail="Reviewers cannot delete documents.")
    doc = db.query(Document).filter(Document.id == document_id, Document.case_id == case_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    name = doc.original_name
    delete_document_chunks(doc.id)
    try:
        Path(doc.file_path).unlink(missing_ok=True)
    except Exception:
        pass
    db.delete(doc)
    db.commit()
    log_audit(db, action="document_delete", details=f"Deleted '{name}'", user=user, case_id=case_id)
    return {"message": f"Document '{name}' deleted."}
