"""FastAPI entrypoint for ForensicQuery – Ask Questions Across Evidence."""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import Base, SessionLocal, engine
from .routers import (
    audit,
    auth,
    cases,
    chat,
    dashboard,
    documents,
    evaluation,
    evidence,
    reports,
    settings as settings_router,
)
from .services.demo_seed import seed_demo_cases, seed_demo_users
from .services.extractor import check_ocr_status
from .services.llm import get_llm_status
from .services.vector_store import get_vector_db_status


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_dirs()
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_users(db)
        if settings.AUTO_SEED_DEMO:
            try:
                seed_demo_cases(db, owner_user=None, assign_all_demo_users=True)
            except Exception as exc:
                print(f"[ForensicQuery] Demo seed warning: {exc}")
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Retrieval-based forensic evidence Q&A over FICTIONAL case documents.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API routers
app.include_router(auth.router)
app.include_router(cases.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(evidence.router)
app.include_router(evaluation.router)
app.include_router(reports.router)
app.include_router(audit.router)
app.include_router(dashboard.router)
app.include_router(settings_router.router)


@app.get("/")
def root():
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "banner": settings.FICTIONAL_BANNER,
        "health": "/health",
        "docs": "/docs",
    }


@app.get("/health")
def health():
    ocr = check_ocr_status()
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "banner": settings.FICTIONAL_BANNER,
        "llm": get_llm_status(),
        "vector_db": get_vector_db_status(),
        "ocr": {
            "available": ocr.available,
            "reason": ocr.reason,
        },
        "min_similarity": settings.MIN_SIMILARITY,
    }
