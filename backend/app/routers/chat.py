"""AI Investigation Chat routes with strict case isolation & persisted conversations."""
import datetime
import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import get_accessible_case, get_current_user
from ..database import get_db
from ..models import Conversation, Message, User
from ..schemas import AskRequest, ConversationCreate
from ..services.audit import log_audit
from ..services.rag import run_rag_pipeline

router = APIRouter(prefix="/api/cases/{case_id}", tags=["chat"])


def _message_out(m: Message) -> dict:
    return {
        "id": m.id,
        "conversation_id": m.conversation_id,
        "role": m.role,
        "content": m.content,
        "standalone_query": m.standalone_query,
        "statements": json.loads(m.statements_json) if m.statements_json else [],
        "citations": json.loads(m.citations_json) if m.citations_json else [],
        "retrieval": json.loads(m.retrieval_json) if m.retrieval_json else None,
        "abstained": m.abstained,
        "mode": m.mode,
        "latency_ms": m.latency_ms,
        "created_at": m.created_at.isoformat(),
    }


@router.get("/conversations")
def list_conversations(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_accessible_case(case_id, user, db)
    convs = (
        db.query(Conversation)
        .filter(Conversation.case_id == case_id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )
    out = []
    for c in convs:
        msg_count = db.query(Message).filter(Message.conversation_id == c.id).count()
        out.append({
            "id": c.id,
            "case_id": c.case_id,
            "title": c.title,
            "message_count": msg_count,
            "created_at": c.created_at.isoformat(),
            "updated_at": c.updated_at.isoformat(),
        })
    return out


@router.post("/conversations")
def create_conversation(
    case_id: str,
    payload: ConversationCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_accessible_case(case_id, user, db, require_write=True)
    conv = Conversation(
        case_id=case_id,
        user_id=user.id,
        title=(payload.title or "New Investigation").strip()[:120],
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return {
        "id": conv.id,
        "case_id": conv.case_id,
        "title": conv.title,
        "message_count": 0,
        "created_at": conv.created_at.isoformat(),
        "updated_at": conv.updated_at.isoformat(),
    }


@router.get("/conversations/{conversation_id}/messages")
def get_messages(
    case_id: str,
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_accessible_case(case_id, user, db)
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.case_id == case_id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found in this case.")
    msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
        .all()
    )
    return [_message_out(m) for m in msgs]


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    case_id: str,
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_accessible_case(case_id, user, db, require_write=True)
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.case_id == case_id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(conv)
    db.commit()
    return {"message": "Conversation deleted."}


@router.post("/ask")
def ask_question(
    case_id: str,
    payload: AskRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_accessible_case(case_id, user, db, require_write=True)
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    # Resolve or create conversation strictly inside this case
    conv = None
    if payload.conversation_id:
        conv = (
            db.query(Conversation)
            .filter(Conversation.id == payload.conversation_id, Conversation.case_id == case_id)
            .first()
        )
    if not conv:
        conv = Conversation(
            case_id=case_id,
            user_id=user.id,
            title=question[:64] + ("..." if len(question) > 64 else ""),
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)

    # Fetch recent conversation history for follow-up rewriting
    prev_msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    history = [{"role": m.role, "content": m.content} for m in prev_msgs[-8:]]

    # Save user message
    user_msg = Message(
        conversation_id=conv.id,
        case_id=case_id,
        role="user",
        content=question,
        mode="user",
    )
    db.add(user_msg)
    db.commit()
    db.refresh(user_msg)

    # Run RAG pipeline strictly scoped to case_id
    result = run_rag_pipeline(
        db=db,
        case_id=case_id,
        question=question,
        history=history,
        use_hybrid=payload.use_hybrid,
        top_k_override=payload.top_k,
    )

    assistant_msg = Message(
        conversation_id=conv.id,
        case_id=case_id,
        role="assistant",
        content=result["answer_text"],
        standalone_query=result["standalone_query"],
        statements_json=json.dumps(result["statements"]),
        citations_json=json.dumps(result["citations"]),
        retrieval_json=json.dumps(result["retrieval"]),
        abstained=result["abstained"],
        mode=result["mode"],
        latency_ms=result["latency_ms"],
    )
    conv.updated_at = datetime.datetime.utcnow()
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    log_audit(
        db,
        action="ai_query",
        details=(
            f"Asked: '{question[:80]}' | mode={result['mode']} | "
            f"abstained={result['abstained']} | best_sim={result['retrieval']['best_semantic_score']}"
        ),
        user=user,
        case_id=case_id,
    )

    return {
        "conversation_id": conv.id,
        "conversation_title": conv.title,
        "user_message": _message_out(user_msg),
        "assistant_message": _message_out(assistant_msg),
        "dropped_citations": result.get("dropped_citations", 0),
    }
