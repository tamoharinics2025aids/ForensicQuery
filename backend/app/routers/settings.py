"""Settings routes (profile, language, LLM status, similarity threshold, OCR & vector DB)."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..config import settings
from ..database import get_db
from ..models import AppSetting, User
from ..schemas import SettingsUpdate
from ..services.extractor import check_ocr_status
from ..services.llm import get_llm_status
from ..services.rag import get_runtime_rag_config
from ..services.vector_store import get_vector_db_status

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("")
def get_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ocr = check_ocr_status()
    return {
        "profile": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "preferred_language": user.preferred_language,
        },
        "rag": get_runtime_rag_config(db),
        "llm": get_llm_status(),
        "vector_db": get_vector_db_status(),
        "ocr": {
            "available": ocr.available,
            "reason": ocr.reason,
        },
        "banner": settings.FICTIONAL_BANNER,
    }


@router.patch("")
def update_settings(
    payload: SettingsUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None and payload.full_name.strip():
        user.full_name = payload.full_name.strip()
    if payload.preferred_language in ("en-US", "ta-IN", "hi-IN"):
        user.preferred_language = payload.preferred_language
    db.commit()

    # Only Admin/Lead can change global RAG thresholds
    if user.role in ("admin", "lead"):
        def _set(key: str, val: str):
            existing = db.query(AppSetting).filter(AppSetting.key == key).first()
            if existing:
                existing.value = val
            else:
                db.add(AppSetting(key=key, value=val))

        if payload.min_similarity is not None:
            _set("min_similarity", str(round(payload.min_similarity, 3)))
        if payload.rag_top_k is not None:
            _set("rag_top_k", str(int(payload.rag_top_k)))
        if payload.hybrid_bm25_weight is not None:
            _set("hybrid_bm25_weight", str(round(payload.hybrid_bm25_weight, 2)))
        db.commit()

    return get_settings(user=user, db=db)
