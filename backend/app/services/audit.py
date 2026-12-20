"""Audit log writer service."""
from typing import Optional
from sqlalchemy.orm import Session
from ..models import AuditLog, User


def log_audit(
    db: Session,
    action: str,
    details: str = "",
    user: Optional[User] = None,
    user_email: Optional[str] = None,
    case_id: Optional[str] = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user.id if user else None,
        user_email=(user.email if user else user_email) or "system",
        case_id=case_id,
        action=action,
        details=details,
    )
    db.add(entry)
    db.commit()
    return entry
