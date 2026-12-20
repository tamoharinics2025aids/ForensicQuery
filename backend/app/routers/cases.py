"""Case CRUD, member assignment, and demo case loader."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..auth import filter_cases_for_user, get_accessible_case, get_current_user
from ..database import get_db
from ..models import Case, CaseMember, Chunk, Conversation, Document, Report, User
from ..schemas import CaseCreate, CaseMemberAssign, CaseOut, CaseUpdate
from ..services.audit import log_audit
from ..services.demo_seed import seed_demo_cases
from ..services.vector_store import delete_case_chunks

router = APIRouter(prefix="/api/cases", tags=["cases"])


def _case_to_out(case: Case, db: Session) -> CaseOut:
    owner = db.query(User).filter(User.id == case.owner_id).first() if case.owner_id else None
    doc_count = db.query(Document).filter(Document.case_id == case.id).count()
    chunk_count = db.query(Chunk).filter(Chunk.case_id == case.id).count()
    conv_count = db.query(Conversation).filter(Conversation.case_id == case.id).count()
    rep_count = db.query(Report).filter(Report.case_id == case.id).count()
    return CaseOut(
        id=case.id,
        case_number=case.case_number,
        title=case.title,
        description=case.description,
        status=case.status,
        owner_id=case.owner_id,
        owner_name=owner.full_name if owner else None,
        is_demo=case.is_demo,
        document_count=doc_count,
        chunk_count=chunk_count,
        conversation_count=conv_count,
        report_count=rep_count,
        created_at=case.created_at.isoformat(),
        updated_at=case.updated_at.isoformat(),
    )


@router.get("", response_model=list[CaseOut])
def list_cases(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cases = filter_cases_for_user(user, db).order_by(Case.updated_at.desc()).all()
    return [_case_to_out(c, db) for c in cases]


@router.post("", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
def create_case(
    payload: CaseCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role not in ("admin", "lead", "investigator"):
        raise HTTPException(status_code=403, detail="Reviewers cannot create new cases.")
    case = Case(
        title=payload.title.strip(),
        case_number=(payload.case_number or "").strip(),
        description=(payload.description or "").strip(),
        status=payload.status if payload.status in ("open", "in_review", "closed", "archived") else "open",
        owner_id=user.id,
    )
    db.add(case)
    db.commit()
    db.refresh(case)
    log_audit(db, action="case_create", details=f"Created case '{case.title}'", user=user, case_id=case.id)
    return _case_to_out(case, db)


@router.post("/load-demo")
def load_demo_case(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "reviewer":
        raise HTTPException(status_code=403, detail="Reviewers cannot seed demo cases.")
    result = seed_demo_cases(db, owner_user=None, assign_all_demo_users=True)
    # Ensure calling user also has membership if not already owner/admin
    if user.role != "admin":
        for cid in (result["primary_case_id"], result["secondary_case_id"]):
            c = db.query(Case).filter(Case.id == cid).first()
            if c and c.owner_id != user.id:
                exists = db.query(CaseMember).filter(
                    CaseMember.case_id == cid, CaseMember.user_id == user.id
                ).first()
                if not exists:
                    db.add(CaseMember(case_id=cid, user_id=user.id, assigned_role=user.role))
        db.commit()
    log_audit(
        db,
        action="demo_case_loaded",
        details="Loaded fictional demo cases UT-2026-014 and OA-2026-003",
        user=user,
        case_id=result["primary_case_id"],
    )
    return result


@router.get("/{case_id}", response_model=CaseOut)
def get_case(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    case = get_accessible_case(case_id, user, db)
    return _case_to_out(case, db)


@router.patch("/{case_id}", response_model=CaseOut)
def update_case(
    case_id: str,
    payload: CaseUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = get_accessible_case(case_id, user, db, require_manage=True)
    if payload.title is not None:
        case.title = payload.title.strip()
    if payload.case_number is not None:
        case.case_number = payload.case_number.strip()
    if payload.description is not None:
        case.description = payload.description.strip()
    if payload.status in ("open", "in_review", "closed", "archived"):
        case.status = payload.status
    db.commit()
    db.refresh(case)
    log_audit(db, action="case_update", details=f"Updated case '{case.title}'", user=user, case_id=case.id)
    return _case_to_out(case, db)


@router.delete("/{case_id}")
def delete_case(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    case = get_accessible_case(case_id, user, db, require_manage=True)
    title = case.title
    delete_case_chunks(case.id)
    log_audit(db, action="case_delete", details=f"Deleted case '{title}'", user=user, case_id=None)
    db.delete(case)
    db.commit()
    return {"message": f"Case '{title}' deleted."}


@router.get("/{case_id}/members")
def list_case_members(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    case = get_accessible_case(case_id, user, db)
    members = db.query(CaseMember).filter(CaseMember.case_id == case.id).all()
    out = []
    for m in members:
        u = db.query(User).filter(User.id == m.user_id).first()
        if u:
            out.append({
                "id": m.id,
                "user_id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "user_role": u.role,
                "assigned_role": m.assigned_role,
                "created_at": m.created_at.isoformat(),
            })
    return out


@router.post("/{case_id}/members")
def assign_case_member(
    case_id: str,
    payload: CaseMemberAssign,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = get_accessible_case(case_id, user, db, require_manage=True)
    target = db.query(User).filter(User.id == payload.user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target user not found.")
    assigned_role = payload.assigned_role if payload.assigned_role in ("lead", "investigator", "reviewer") else "investigator"
    existing = db.query(CaseMember).filter(
        CaseMember.case_id == case.id, CaseMember.user_id == target.id
    ).first()
    if existing:
        existing.assigned_role = assigned_role
    else:
        db.add(CaseMember(case_id=case.id, user_id=target.id, assigned_role=assigned_role))
    db.commit()
    log_audit(
        db,
        action="member_assigned",
        details=f"Assigned {target.email} as {assigned_role}",
        user=user,
        case_id=case.id,
    )
    return {"message": f"Assigned {target.full_name} to case as {assigned_role}."}


@router.delete("/{case_id}/members/{member_user_id}")
def remove_case_member(
    case_id: str,
    member_user_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = get_accessible_case(case_id, user, db, require_manage=True)
    m = db.query(CaseMember).filter(
        CaseMember.case_id == case.id, CaseMember.user_id == member_user_id
    ).first()
    if not m:
        raise HTTPException(status_code=404, detail="Member not found in this case.")
    db.delete(m)
    db.commit()
    log_audit(db, action="member_removed", details=f"Removed user {member_user_id} from case", user=user, case_id=case.id)
    return {"message": "Member removed."}
