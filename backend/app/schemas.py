"""Pydantic schemas for request/response validation."""
from typing import Any, Optional
from pydantic import BaseModel, Field


# ---------- Auth ----------
class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    full_name: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    role: str = Field(default="investigator")


class LoginRequest(BaseModel):
    email: str
    password: str


class RoleUpdateRequest(BaseModel):
    role: str


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    preferred_language: str
    created_at: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- Cases ----------
class CaseCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    case_number: Optional[str] = ""
    description: Optional[str] = ""
    status: Optional[str] = "open"


class CaseUpdate(BaseModel):
    title: Optional[str] = None
    case_number: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None


class CaseMemberAssign(BaseModel):
    user_id: str
    assigned_role: str = "investigator"


class CaseOut(BaseModel):
    id: str
    case_number: str
    title: str
    description: str
    status: str
    owner_id: Optional[str]
    owner_name: Optional[str] = None
    is_demo: bool
    document_count: int = 0
    chunk_count: int = 0
    conversation_count: int = 0
    report_count: int = 0
    created_at: str
    updated_at: str


# ---------- Documents ----------
class DocumentOut(BaseModel):
    id: str
    case_id: str
    original_name: str
    file_type: str
    category: str
    file_size: int
    sha256: str
    page_count: int
    chunk_count: int
    status: str
    error_message: Optional[str]
    uploaded_by: Optional[str]
    uploaded_at: str


# ---------- Chat ----------
class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = None
    use_hybrid: bool = True
    top_k: Optional[int] = None


class ConversationCreate(BaseModel):
    title: Optional[str] = "New Investigation"


# ---------- Settings ----------
class SettingsUpdate(BaseModel):
    full_name: Optional[str] = None
    preferred_language: Optional[str] = None
    min_similarity: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    rag_top_k: Optional[int] = Field(default=None, ge=1, le=20)
    hybrid_bm25_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
