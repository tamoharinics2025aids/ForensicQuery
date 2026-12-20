"""JWT authentication, bcrypt password hashing, and RBAC helpers."""
import datetime
from typing import Optional
import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import Case, CaseMember, User

VALID_ROLES = {"admin", "lead", "investigator", "reviewer"}
security = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=10)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: str, role: str, email: str) -> str:
    expire = datetime.datetime.utcnow() + datetime.timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {
        "sub": user_id,
        "role": role,
        "email": email,
        "exp": expire,
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
        )
    token = credentials.credentials
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token.")
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please sign in again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token.")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account not found.")
    return user


def require_roles(*allowed_roles: str):
    def _dep(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied. Required role: {', '.join(allowed_roles)}.",
            )
        return user
    return _dep


def get_accessible_case(
    case_id: str,
    user: User,
    db: Session,
    require_write: bool = False,
    require_manage: bool = False,
) -> Case:
    """
    Verify case exists AND user has access (strict RBAC + case isolation).
    - admin: full access to every case
    - lead: full access to owned cases or cases assigned as lead; read/write on assigned cases
    - investigator: read/write (upload, chat, reports) on assigned or owned cases; cannot delete/manage case
    - reviewer: read-only on assigned or owned cases
    """
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")

    if user.role == "admin":
        return case

    is_owner = case.owner_id == user.id
    membership = (
        db.query(CaseMember)
        .filter(CaseMember.case_id == case_id, CaseMember.user_id == user.id)
        .first()
    )

    if not is_owner and not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. You are not assigned to this case.",
        )

    effective_role = user.role
    if membership and user.role == "reviewer":
        effective_role = "reviewer"
    elif membership and membership.assigned_role == "reviewer" and not is_owner:
        effective_role = "reviewer"

    if require_manage:
        if not (is_owner and user.role == "lead") and not (
            membership and membership.assigned_role == "lead" and user.role == "lead"
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only Admin or Lead Investigator owning this case can perform this action.",
            )

    if require_write and effective_role == "reviewer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Reviewers have read-only access and cannot modify or query this case.",
        )

    return case


def filter_cases_for_user(user: User, db: Session):
    """Return SQLAlchemy query scoped strictly to cases user can see."""
    if user.role == "admin":
        return db.query(Case)
    member_case_ids = [
        m.case_id for m in db.query(CaseMember.case_id).filter(CaseMember.user_id == user.id).all()
    ]
    return db.query(Case).filter((Case.owner_id == user.id) | (Case.id.in_(member_case_ids)))
