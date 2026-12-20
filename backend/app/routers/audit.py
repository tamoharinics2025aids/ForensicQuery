"""Audit log routes (Admin and Lead Investigator only)."""
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..auth import require_roles
from ..database import get_db
from ..models import AuditLog, User

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("")
def list_audit_logs(
    action: Optional[str] = Query(default=None),
    case_id: Optional[str] = Query(default=None),
    user_email: Optional[str] = Query(default=None),
    limit: int = Query(default=150, ge=1, le=500),
    user: User = Depends(require_roles("admin", "lead")),
    db: Session = Depends(get_db),
):
    query = db.query(AuditLog)
    if action and action != "all":
        query = query.filter(AuditLog.action == action)
    if case_id and case_id != "all":
        query = query.filter(AuditLog.case_id == case_id)
    if user_email:
        query = query.filter(AuditLog.user_email.ilike(f"%{user_email.strip()}%"))

    logs = query.order_by(AuditLog.created_at.desc()).limit(limit).all()
    actions = [r[0] for r in db.query(AuditLog.action).distinct().order_by(AuditLog.action).all()]
    return {
        "total": len(logs),
        "available_actions": actions,
        "logs": [
            {
                "id": entry.id,
                "user_id": entry.user_id,
                "user_email": entry.user_email,
                "case_id": entry.case_id,
                "action": entry.action,
                "details": entry.details,
                "created_at": entry.created_at.isoformat(),
            }
            for entry in logs
        ],
    }
