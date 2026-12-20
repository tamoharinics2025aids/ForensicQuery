"""Authentication & Admin user management routes."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..auth import (
    VALID_ROLES,
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from ..database import get_db
from ..models import User
from ..schemas import LoginRequest, RegisterRequest, RoleUpdateRequest, TokenResponse, UserOut
from ..services.audit import log_audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _user_out(u: User) -> UserOut:
    return UserOut(
        id=u.id,
        email=u.email,
        full_name=u.full_name,
        role=u.role,
        preferred_language=u.preferred_language,
        created_at=u.created_at.isoformat(),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if "@" not in email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    # Self-registration allows investigator, lead, or reviewer (admin only assigned by existing admin)
    requested_role = payload.role.lower().strip()
    role = requested_role if requested_role in ("lead", "investigator", "reviewer") else "investigator"

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=role,
        preferred_language="en-US",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    log_audit(db, action="user_register", details=f"Registered new account ({role})", user=user)
    token = create_access_token(user.id, user.role, user.email)
    return TokenResponse(access_token=token, user=_user_out(user))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        log_audit(db, action="login_failed", details=f"Failed login attempt for {email}", user_email=email)
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    log_audit(db, action="login", details=f"User signed in ({user.role})", user=user)
    token = create_access_token(user.id, user.role, user.email)
    return TokenResponse(access_token=token, user=_user_out(user))


@router.post("/logout")
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    log_audit(db, action="logout", details="User signed out", user=user)
    return {"message": "Signed out successfully."}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return _user_out(user)


@router.get("/users", response_model=list[UserOut])
def list_users(
    user: User = Depends(require_roles("admin", "lead")),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.created_at.asc()).all()
    return [_user_out(u) for u in users]


@router.patch("/users/{user_id}/role", response_model=UserOut)
def update_user_role(
    user_id: str,
    payload: RoleUpdateRequest,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    new_role = payload.role.lower().strip()
    if new_role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role. Must be one of: {', '.join(sorted(VALID_ROLES))}")
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    old_role = target.role
    target.role = new_role
    db.commit()
    db.refresh(target)
    log_audit(
        db,
        action="role_change",
        details=f"Changed {target.email} role from {old_role} to {new_role}",
        user=admin,
    )
    return _user_out(target)
