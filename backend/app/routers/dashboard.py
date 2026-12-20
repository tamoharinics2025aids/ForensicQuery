"""Dashboard statistics and charts scoped to user's accessible cases."""
import datetime
from collections import Counter
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import filter_cases_for_user, get_current_user
from ..database import get_db
from ..models import AuditLog, Chunk, Document, Message, Report, User

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("")
def get_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cases = filter_cases_for_user(user, db).order_by(
        # show most recently updated first
        User.created_at if False else None
    ) if False else filter_cases_for_user(user, db).all()

    case_ids = [c.id for c in cases]
    docs = db.query(Document).filter(Document.case_id.in_(case_ids)).all() if case_ids else []
    chunk_count = db.query(Chunk).filter(Chunk.case_id.in_(case_ids)).count() if case_ids else 0
    query_msgs = (
        db.query(Message)
        .filter(Message.case_id.in_(case_ids), Message.role == "user")
        .all()
        if case_ids
        else []
    )
    report_count = db.query(Report).filter(Report.case_id.in_(case_ids)).count() if case_ids else 0

    # Documents by type chart
    type_counts = Counter(d.file_type.upper() for d in docs)
    docs_by_type = [{"type": k, "count": v} for k, v in sorted(type_counts.items())]

    # Queries per day (last 7 days)
    today = datetime.date.today()
    day_buckets = {(today - datetime.timedelta(days=i)).isoformat(): 0 for i in range(6, -1, -1)}
    for m in query_msgs:
        day_str = m.created_at.date().isoformat()
        if day_str in day_buckets:
            day_buckets[day_str] += 1
    queries_per_day = [{"date": k[5:], "full_date": k, "queries": v} for k, v in day_buckets.items()]

    # Recent investigations (cases)
    recent_cases = sorted(cases, key=lambda c: c.updated_at, reverse=True)[:5]
    recent_cases_out = [
        {
            "id": c.id,
            "case_number": c.case_number,
            "title": c.title,
            "status": c.status,
            "is_demo": c.is_demo,
            "document_count": sum(1 for d in docs if d.case_id == c.id),
            "updated_at": c.updated_at.isoformat(),
        }
        for c in recent_cases
    ]

    # Recent activity scoped appropriately
    audit_q = db.query(AuditLog)
    if user.role != "admin":
        if case_ids:
            audit_q = audit_q.filter((AuditLog.case_id.in_(case_ids)) | (AuditLog.user_id == user.id))
        else:
            audit_q = audit_q.filter(AuditLog.user_id == user.id)
    recent_activity = [
        {
            "id": a.id,
            "action": a.action,
            "details": a.details,
            "user_email": a.user_email,
            "case_id": a.case_id,
            "created_at": a.created_at.isoformat(),
        }
        for a in audit_q.order_by(AuditLog.created_at.desc()).limit(10).all()
    ]

    return {
        "totals": {
            "cases": len(cases),
            "documents": len(docs),
            "chunks": chunk_count,
            "queries": len(query_msgs),
            "reports": report_count,
        },
        "charts": {
            "documents_by_type": docs_by_type,
            "queries_per_day": queries_per_day,
        },
        "recent_cases": recent_cases_out,
        "recent_activity": recent_activity,
    }
