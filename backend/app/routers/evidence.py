"""Evidence Explorer, Timeline, and Relationship Graph routes."""
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..auth import get_accessible_case, get_current_user
from ..database import get_db
from ..models import Chunk, Document, User
from ..services.graph import build_case_graph
from ..services.timeline import build_case_timeline

router = APIRouter(prefix="/api/cases/{case_id}", tags=["evidence"])


@router.get("/evidence")
def explore_evidence(
    case_id: str,
    q: Optional[str] = Query(default=None),
    document_id: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    date: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_accessible_case(case_id, user, db)
    query = db.query(Chunk).filter(Chunk.case_id == case_id)
    if document_id:
        query = query.filter(Chunk.document_id == document_id)
    if category and category != "all":
        query = query.filter(Chunk.category == category)
    if date:
        query = query.filter(Chunk.detected_date.contains(date))
    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(Chunk.text.ilike(pattern) | Chunk.document_name.ilike(pattern))

    chunks = query.order_by(Chunk.document_name.asc(), Chunk.page_number.asc()).limit(200).all()
    docs = {d.id: d for d in db.query(Document).filter(Document.case_id == case_id).all()}

    items = []
    for c in chunks:
        doc = docs.get(c.document_id)
        items.append({
            "chunk_id": c.id,
            "document_id": c.document_id,
            "document_name": doc.original_name if doc else c.document_name,
            "file_type": doc.file_type if doc else "unknown",
            "category": doc.category if doc else c.category,
            "sha256": doc.sha256 if doc else "",
            "uploaded_at": doc.uploaded_at.isoformat() if doc else "",
            "page_number": c.page_number,
            "page_label": c.page_label,
            "char_start": c.char_start,
            "char_end": c.char_end,
            "detected_date": c.detected_date,
            "detected_time": c.detected_time,
            "text": c.text,
            "source_type": "extracted_from_document",
        })
    return {
        "total": len(items),
        "items": items,
        "documents": [
            {"id": d.id, "original_name": d.original_name, "category": d.category, "file_type": d.file_type}
            for d in docs.values()
        ],
    }


@router.get("/timeline")
def get_timeline(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_accessible_case(case_id, user, db)
    events = build_case_timeline(db, case_id)
    conflicts = sum(1 for e in events if e.get("conflict"))
    return {
        "total_events": len(events),
        "conflict_events": conflicts,
        "events": events,
    }


@router.get("/graph")
def get_graph(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_accessible_case(case_id, user, db)
    return build_case_graph(db, case_id)
