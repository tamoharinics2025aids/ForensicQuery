"""
Plain-Python RAG pipeline for ForensicQuery (NO LangChain):
1. Follow-up query rewriting (when conversation history exists & LLM configured)
2. Hybrid retrieval (Chroma semantic top-k + BM25 via rank-bm25), strictly filtered by case_id
3. HARD ABSTENTION GUARD: if best semantic similarity < MIN_SIMILARITY, abstain WITHOUT calling LLM
4. Structured JSON generation strictly grounded in retrieved chunks
5. Strict CITATION VERIFICATION: drop invalid chunk_ids, downgrade uncited documented_fact -> inference,
   and attach document names/pages/excerpts/hashes strictly from SQLite metadata.
"""
import re
import time
from typing import Optional
from rank_bm25 import BM25Okapi
from sqlalchemy.orm import Session

from ..config import settings
from ..models import AppSetting, Chunk, Document
from .llm import call_llm, extract_json_object, is_llm_configured
from .vector_store import query_case_chunks

VALID_STATEMENT_TYPES = {
    "documented_fact",
    "inference",
    "contradiction",
    "missing_information",
}


def get_runtime_rag_config(db: Session) -> dict:
    """Allow Settings page overrides persisted in SQLite."""
    rows = {r.key: r.value for r in db.query(AppSetting).all()}
    return {
        "min_similarity": float(rows.get("min_similarity", settings.MIN_SIMILARITY)),
        "top_k": int(rows.get("rag_top_k", settings.RAG_TOP_K)),
        "bm25_weight": float(rows.get("hybrid_bm25_weight", settings.HYBRID_BM25_WEIGHT)),
    }


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def rewrite_followup_query(
    question: str,
    history: list[dict],
) -> tuple[str, bool]:
    """Rewrite a follow-up question into a standalone query using recent turns."""
    if not history:
        return question, False
    recent = history[-6:]
    if not is_llm_configured():
        # Retrieval-only heuristic: keep user question unchanged so we never invent context
        return question, False

    transcript = "\n".join(
        f"{m['role'].upper()}: {m['content'][:300]}" for m in recent if m.get("content")
    )
    sys_prompt = (
        "You rewrite a follow-up investigator question into a concise standalone search query "
        "using only nouns/entities from the conversation history. Return ONLY the rewritten query text, "
        "with no quotes or commentary. If the question is already standalone, return it unchanged."
    )
    user_prompt = f"Conversation history:\n{transcript}\n\nFollow-up question: {question}"
    try:
        rewritten = call_llm(sys_prompt, user_prompt, temperature=0.0, json_mode=False, timeout=15.0)
        rewritten = rewritten.strip().strip('"').strip("'")
        if rewritten and len(rewritten) < 500:
            return rewritten, rewritten.lower() != question.lower()
    except Exception:
        pass
    return question, False


def retrieve_evidence(
    db: Session,
    case_id: str,
    query: str,
    top_k: int = 8,
    use_hybrid: bool = True,
    bm25_weight: float = 0.35,
) -> tuple[list[dict], float]:
    """
    Retrieve chunks strictly scoped to case_id.
    Returns (ranked_hits, best_semantic_similarity).
    """
    # Step 1: Semantic search from Chroma (strictly filtered by case_id)
    sem_candidates = query_case_chunks(case_id=case_id, query_text=query, top_k=max(top_k * 2, 12))
    best_sem_score = max((h["semantic_score"] for h in sem_candidates), default=0.0)

    if not sem_candidates:
        return [], 0.0

    # Build lookup of all DB chunks in this case ONLY for BM25 and authentic metadata
    case_chunks = db.query(Chunk).filter(Chunk.case_id == case_id).all()
    chunk_by_id = {c.id: c for c in case_chunks}
    doc_ids = list({c.document_id for c in case_chunks})
    docs = db.query(Document).filter(Document.id.in_(doc_ids)).all() if doc_ids else []
    doc_by_id = {d.id: d for d in docs}

    bm25_scores_map: dict[str, float] = {}
    if use_hybrid and case_chunks:
        tokenized_corpus = [_tokenize(c.text) for c in case_chunks]
        query_tokens = _tokenize(query)
        if query_tokens:
            bm25 = BM25Okapi(tokenized_corpus)
            raw_scores = bm25.get_scores(query_tokens)
            max_bm25 = max(raw_scores) if len(raw_scores) > 0 else 0.0
            if max_bm25 > 0:
                for c, s in zip(case_chunks, raw_scores):
                    bm25_scores_map[c.id] = float(s) / float(max_bm25)

    # Combine candidate pool (semantic hits + top BM25 hits if hybrid enabled)
    merged: dict[str, dict] = {}
    for h in sem_candidates:
        cid = h["chunk_id"]
        if cid not in chunk_by_id:
            continue  # Must exist in SQLite for this case
        merged[cid] = {
            "chunk_id": cid,
            "semantic_score": h["semantic_score"],
            "bm25_score": round(bm25_scores_map.get(cid, 0.0), 4),
        }

    if use_hybrid and bm25_scores_map:
        top_bm25_ids = sorted(bm25_scores_map.items(), key=lambda kv: kv[1], reverse=True)[:top_k]
        for cid, bscore in top_bm25_ids:
            if bscore > 0.2 and cid not in merged and cid in chunk_by_id:
                merged[cid] = {
                    "chunk_id": cid,
                    "semantic_score": 0.0,
                    "bm25_score": round(bscore, 4),
                }

    # Final hybrid score ranking
    ranked = []
    w_bm25 = max(0.0, min(0.6, bm25_weight)) if use_hybrid else 0.0
    w_sem = 1.0 - w_bm25
    for cid, scores in merged.items():
        chunk = chunk_by_id[cid]
        doc = doc_by_id.get(chunk.document_id)
        if not doc:
            continue
        hybrid = round(w_sem * scores["semantic_score"] + w_bm25 * scores["bm25_score"], 4)
        ranked.append(
            {
                "chunk_id": chunk.id,
                "document_id": chunk.document_id,
                "document_name": doc.original_name,
                "category": doc.category,
                "sha256": doc.sha256,
                "uploaded_at": doc.uploaded_at.isoformat(),
                "page_number": chunk.page_number,
                "page_label": chunk.page_label,
                "char_start": chunk.char_start,
                "char_end": chunk.char_end,
                "detected_date": chunk.detected_date,
                "detected_time": chunk.detected_time,
                "text": chunk.text,
                "semantic_score": scores["semantic_score"],
                "bm25_score": scores["bm25_score"],
                "hybrid_score": hybrid,
            }
        )

    ranked.sort(key=lambda x: x["hybrid_score"], reverse=True)
    return ranked[:top_k], best_sem_score


def build_citation_meta(chunk_hit: dict) -> dict:
    """Build verified citation object strictly from stored database metadata."""
    excerpt = chunk_hit["text"].strip()
    if len(excerpt) > 420:
        excerpt = excerpt[:420].rstrip() + "..."
    return {
        "chunk_id": chunk_hit["chunk_id"],
        "document_id": chunk_hit["document_id"],
        "document_name": chunk_hit["document_name"],
        "page_number": chunk_hit["page_number"],
        "page_label": chunk_hit["page_label"],
        "char_start": chunk_hit["char_start"],
        "char_end": chunk_hit["char_end"],
        "excerpt": excerpt,
        "sha256": chunk_hit["sha256"],
        "uploaded_at": chunk_hit["uploaded_at"],
        "category": chunk_hit["category"],
        "semantic_score": chunk_hit["semantic_score"],
        "bm25_score": chunk_hit["bm25_score"],
        "hybrid_score": chunk_hit["hybrid_score"],
    }


def verify_and_format_statements(
    raw_statements: list,
    retrieved_map: dict[str, dict],
) -> tuple[list[dict], list[dict], int]:
    """
    Strictly verify every cited chunk_id against retrieved_map for this case.
    - Drop invalid/hallucinated chunk_ids.
    - Any documented_fact with zero valid citations is downgraded to inference.
    - Return (verified_statements, unique_citations_list, dropped_citation_count).
    """
    verified: list[dict] = []
    used_citation_ids: list[str] = []
    dropped_count = 0

    for item in raw_statements:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text", "")).strip()
        if not text:
            continue
        stype = str(item.get("type", "inference")).strip().lower()
        if stype not in VALID_STATEMENT_TYPES:
            stype = "inference"

        raw_cits = item.get("citations") or []
        if not isinstance(raw_cits, list):
            raw_cits = []

        valid_cits: list[dict] = []
        seen_local = set()
        for cid in raw_cits:
            cid_str = str(cid).strip()
            if cid_str in retrieved_map and cid_str not in seen_local:
                seen_local.add(cid_str)
                valid_cits.append(build_citation_meta(retrieved_map[cid_str]))
                if cid_str not in used_citation_ids:
                    used_citation_ids.append(cid_str)
            elif cid_str not in retrieved_map:
                dropped_count += 1

        downgraded = False
        if stype == "documented_fact" and not valid_cits:
            stype = "inference"
            downgraded = True

        verified.append(
            {
                "text": text,
                "type": stype,
                "citations": valid_cits,
                "downgraded_from_fact": downgraded,
            }
        )

    all_citations = [build_citation_meta(retrieved_map[cid]) for cid in used_citation_ids]
    return verified, all_citations, dropped_count


def _build_llm_prompt(question: str, hits: list[dict]) -> tuple[str, str]:
    system_prompt = (
        "You are ForensicQuery, a strict evidence-grounded forensic assistant analyzing FICTIONAL case documents. "
        "Answer ONLY using the provided retrieved excerpts. Do NOT use outside knowledge and do NOT invent facts, "
        "names, dates, times, page numbers, serial numbers, or document titles.\n\n"
        f"CRITICAL ABSTENTION RULE: If the retrieved excerpts do NOT contain sufficient information to answer the "
        f"question, return EXACTLY:\n"
        f'{{"statements": [{{"text": "{settings.ABSTENTION_TEXT}", "type": "missing_information", "citations": []}}]}}\n\n'
        "CONTRADICTION RULE: If two or more sources disagree (e.g., different times, clothing, directions), "
        "report BOTH conflicting claims explicitly with type \"contradiction\" and cite the respective chunk_ids. "
        "Never silently pick one source over another.\n\n"
        "OUTPUT FORMAT: Return ONLY valid JSON with this exact schema:\n"
        "{\n"
        '  "statements": [\n'
        "    {\n"
        '      "text": "clear concise statement",\n'
        '      "type": "documented_fact | inference | contradiction | missing_information",\n'
        '      "citations": ["chunk_id_1", "chunk_id_2"]\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "Every documented_fact and contradiction MUST cite exact chunk_id strings copied verbatim from the evidence list."
    )

    context_blocks = []
    for i, h in enumerate(hits, start=1):
        context_blocks.append(
            f"[EVIDENCE {i}] chunk_id={h['chunk_id']} | document={h['document_name']} | "
            f"location={h['page_label']}\n{h['text']}"
        )
    user_prompt = (
        f"RETRIEVED EVIDENCE EXCERPTS:\n\n"
        + "\n\n---\n\n".join(context_blocks)
        + f"\n\nINVESTIGATOR QUESTION: {question}"
    )
    return system_prompt, user_prompt


def run_rag_pipeline(
    db: Session,
    case_id: str,
    question: str,
    history: Optional[list[dict]] = None,
    use_hybrid: bool = True,
    top_k_override: Optional[int] = None,
    min_similarity_override: Optional[float] = None,
) -> dict:
    """Execute full ForensicQuery RAG pipeline and return structured answer payload."""
    t0 = time.perf_counter()
    cfg = get_runtime_rag_config(db)
    top_k = top_k_override or cfg["top_k"]
    min_sim = min_similarity_override if min_similarity_override is not None else cfg["min_similarity"]

    # 1. Rewrite follow-up query if history exists
    standalone_query, was_rewritten = rewrite_followup_query(question, history or [])

    # 2. Retrieve strictly inside case_id
    hits, best_sem_score = retrieve_evidence(
        db=db,
        case_id=case_id,
        query=standalone_query,
        top_k=top_k,
        use_hybrid=use_hybrid,
        bm25_weight=cfg["bm25_weight"],
    )

    retrieval_meta = {
        "standalone_query": standalone_query,
        "was_rewritten": was_rewritten,
        "best_semantic_score": round(best_sem_score, 4),
        "min_similarity_threshold": min_sim,
        "use_hybrid": use_hybrid,
        "bm25_weight": cfg["bm25_weight"],
        "hit_count": len(hits),
        "hits": [
            {
                "chunk_id": h["chunk_id"],
                "document_id": h["document_id"],
                "document_name": h["document_name"],
                "page_number": h["page_number"],
                "page_label": h["page_label"],
                "semantic_score": h["semantic_score"],
                "bm25_score": h["bm25_score"],
                "hybrid_score": h["hybrid_score"],
                "excerpt": h["text"][:280] + ("..." if len(h["text"]) > 280 else ""),
            }
            for h in hits
        ],
    }

    # 3. HARD ABSTENTION GUARD (WITHOUT calling the LLM)
    if not hits or best_sem_score < min_sim:
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        retrieval_meta["abstention_reason"] = (
            "No documents indexed for this case."
            if not hits
            else f"Best semantic similarity ({best_sem_score:.3f}) is below threshold ({min_sim:.3f})."
        )
        return {
            "answer_text": settings.ABSTENTION_TEXT,
            "standalone_query": standalone_query,
            "abstained": True,
            "mode": "abstained",
            "statements": [
                {
                    "text": settings.ABSTENTION_TEXT,
                    "type": "missing_information",
                    "citations": [],
                    "downgraded_from_fact": False,
                }
            ],
            "citations": [],
            "retrieval": retrieval_meta,
            "dropped_citations": 0,
            "latency_ms": latency_ms,
        }

    retrieved_map = {h["chunk_id"]: h for h in hits}

    # 4. RETRIEVAL-ONLY MODE if no LLM API key configured (honest fallback)
    if not is_llm_configured():
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        top_cits = [build_citation_meta(h) for h in hits[:5]]
        statements = [
            {
                "text": (
                    f"From {h['document_name']} ({h['page_label']}): "
                    + (h["text"][:320].strip() + ("..." if len(h["text"]) > 320 else ""))
                ),
                "type": "documented_fact",
                "citations": [build_citation_meta(h)],
                "downgraded_from_fact": False,
            }
            for h in hits[:5]
        ]
        summary_text = (
            "RETRIEVAL-ONLY MODE (no LLM API key configured — no AI synthesis was generated). "
            f"Showing top {len(statements)} retrieved evidence excerpt(s)."
        )
        return {
            "answer_text": summary_text,
            "standalone_query": standalone_query,
            "abstained": False,
            "mode": "retrieval_only",
            "statements": statements,
            "citations": top_cits,
            "retrieval": retrieval_meta,
            "dropped_citations": 0,
            "latency_ms": latency_ms,
        }

    # 5. Call LLM for structured JSON grounded answer
    sys_prompt, user_prompt = _build_llm_prompt(question, hits)
    try:
        raw_response = call_llm(sys_prompt, user_prompt, temperature=0.1, json_mode=True)
    except Exception as exc:
        # Honest fallback: surface real LLM error alongside retrieved excerpts
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        top_cits = [build_citation_meta(h) for h in hits[:4]]
        statements = [
            {
                "text": (
                    f"From {h['document_name']} ({h['page_label']}): "
                    + (h["text"][:280].strip() + ("..." if len(h["text"]) > 280 else ""))
                ),
                "type": "documented_fact",
                "citations": [build_citation_meta(h)],
                "downgraded_from_fact": False,
            }
            for h in hits[:4]
        ]
        retrieval_meta["llm_error"] = str(exc)
        return {
            "answer_text": f"LLM call failed ({exc}). Showing verified retrieved excerpts instead.",
            "standalone_query": standalone_query,
            "abstained": False,
            "mode": "retrieval_only",
            "statements": statements,
            "citations": top_cits,
            "retrieval": retrieval_meta,
            "dropped_citations": 0,
            "latency_ms": latency_ms,
        }

    # Check if LLM returned exact abstention text directly
    if settings.ABSTENTION_TEXT.lower() in raw_response.lower() and "documented_fact" not in raw_response:
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        return {
            "answer_text": settings.ABSTENTION_TEXT,
            "standalone_query": standalone_query,
            "abstained": True,
            "mode": "abstained",
            "statements": [
                {
                    "text": settings.ABSTENTION_TEXT,
                    "type": "missing_information",
                    "citations": [],
                    "downgraded_from_fact": False,
                }
            ],
            "citations": [],
            "retrieval": retrieval_meta,
            "dropped_citations": 0,
            "latency_ms": latency_ms,
        }

    parsed = extract_json_object(raw_response)
    if not parsed or not isinstance(parsed.get("statements"), list):
        # Could not parse JSON; avoid inventing citations — wrap raw text honestly as inference
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        return {
            "answer_text": raw_response.strip(),
            "standalone_query": standalone_query,
            "abstained": False,
            "mode": "llm",
            "statements": [
                {
                    "text": raw_response.strip(),
                    "type": "inference",
                    "citations": [],
                    "downgraded_from_fact": False,
                }
            ],
            "citations": [],
            "retrieval": retrieval_meta,
            "dropped_citations": 0,
            "latency_ms": latency_ms,
        }

    # 6. Strict CITATION VERIFICATION
    verified_statements, all_citations, dropped = verify_and_format_statements(
        parsed["statements"], retrieved_map
    )

    if not verified_statements:
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        return {
            "answer_text": settings.ABSTENTION_TEXT,
            "standalone_query": standalone_query,
            "abstained": True,
            "mode": "abstained",
            "statements": [
                {
                    "text": settings.ABSTENTION_TEXT,
                    "type": "missing_information",
                    "citations": [],
                    "downgraded_from_fact": False,
                }
            ],
            "citations": [],
            "retrieval": retrieval_meta,
            "dropped_citations": dropped,
            "latency_ms": latency_ms,
        }

    # Honor LLM abstention inside structured JSON
    if (
        len(verified_statements) == 1
        and verified_statements[0]["text"].strip().lower() == settings.ABSTENTION_TEXT.lower()
    ):
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        return {
            "answer_text": settings.ABSTENTION_TEXT,
            "standalone_query": standalone_query,
            "abstained": True,
            "mode": "abstained",
            "statements": verified_statements,
            "citations": [],
            "retrieval": retrieval_meta,
            "dropped_citations": dropped,
            "latency_ms": latency_ms,
        }

    answer_text = " ".join(s["text"] for s in verified_statements)
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)
    return {
        "answer_text": answer_text,
        "standalone_query": standalone_query,
        "abstained": False,
        "mode": "llm",
        "statements": verified_statements,
        "citations": all_citations,
        "retrieval": retrieval_meta,
        "dropped_citations": dropped,
        "latency_ms": latency_ms,
    }
