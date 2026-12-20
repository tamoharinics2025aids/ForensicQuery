"""Application configuration loaded from environment variables."""
from pathlib import Path
import os
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
ROOT_DIR = BASE_DIR.parent  # forensicquery/

# Load .env from project root or backend/
load_dotenv(ROOT_DIR / ".env")
load_dotenv(BASE_DIR / ".env")


class Settings:
    APP_ENV: str = os.getenv("APP_ENV", "development")
    APP_NAME: str = "ForensicQuery – Ask Questions Across Evidence"
    APP_VERSION: str = "1.0.0"

    CORS_ORIGINS: list[str] = [
        o.strip()
        for o in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000",
        ).split(",")
        if o.strip()
    ]

    JWT_SECRET: str = os.getenv(
        "JWT_SECRET",
        "dev-only-change-in-production-forensicquery-secret-key-2026",
    )
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))

    # Storage paths resolved relative to backend/
    DATA_DIR: Path = BASE_DIR / "data"
    UPLOAD_DIR: Path = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "data" / "uploads")))
    CHROMA_DIR: Path = Path(os.getenv("CHROMA_DIR", str(BASE_DIR / "data" / "chroma")))
    DEMO_FILES_DIR: Path = Path(
        os.getenv("DEMO_FILES_DIR", str(BASE_DIR / "data" / "demo_case_files"))
    )
    REPORTS_DIR: Path = Path(os.getenv("REPORTS_DIR", str(BASE_DIR / "data" / "reports")))
    EMBEDDING_CACHE_PATH: Path = Path(
        os.getenv("EMBEDDING_CACHE_PATH", str(BASE_DIR / "data" / "embedding_cache.db"))
    )

    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(BASE_DIR / 'data' / 'forensicquery.db').as_posix()}",
    )

    # RAG & embeddings
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    RAG_TOP_K: int = int(os.getenv("RAG_TOP_K", "8"))
    HYBRID_BM25_WEIGHT: float = float(os.getenv("HYBRID_BM25_WEIGHT", "0.35"))
    MIN_SIMILARITY: float = float(os.getenv("MIN_SIMILARITY", "0.35"))
    CHUNK_TARGET_TOKENS: int = int(os.getenv("CHUNK_TARGET_TOKENS", "500"))
    CHUNK_OVERLAP_TOKENS: int = int(os.getenv("CHUNK_OVERLAP_TOKENS", "80"))

    # LLM wrapper
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "gemini").lower().strip()
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "").strip()
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gemini-2.0-flash").strip()
    LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "").strip()

    # Optional OCR
    TESSERACT_CMD: str = os.getenv("TESSERACT_CMD", "").strip()

    # Auto-seed fictional demo data
    AUTO_SEED_DEMO: bool = os.getenv("AUTO_SEED_DEMO", "true").lower() in ("true", "1", "yes")

    ABSTENTION_TEXT: str = "Insufficient evidence found in the uploaded documents."
    FICTIONAL_BANNER: str = (
        "FICTIONAL DATA ONLY – SIMULATION. Not real evidence or legal advice."
    )

    def ensure_dirs(self) -> None:
        for d in (
            self.DATA_DIR,
            self.UPLOAD_DIR,
            self.CHROMA_DIR,
            self.DEMO_FILES_DIR,
            self.REPORTS_DIR,
            self.EMBEDDING_CACHE_PATH.parent,
        ):
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
