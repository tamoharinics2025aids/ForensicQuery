"""Investigation report generator (PDF via reportlab + DOCX via python-docx)."""
import datetime
import json
from pathlib import Path
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Case, Chunk, Document, Message, Report
from .llm import call_llm, extract_json_object, is_llm_configured
from .timeline import build_case_timeline


def _gather_report_data(db: Session, case: Case) -> dict:
    docs = db.query(Document).filter(Document.case_id == case.id).order_by(Document.uploaded_at).all()
    chunks = db.query(Chunk).filter(Chunk.case_id == case.id).all()
    messages = (
        db.query(Message)
        .filter(Message.case_id == case.id, Message.role == "assistant")
        .order_by(Message.created_at)
        .all()
    )
    timeline = build_case_timeline(db, case.id)

    verified_facts: list[dict] = []
    ai_interpretations: list[dict] = []
    contradictions: list[dict] = []
    missing_evidence: list[dict] = []

    seen_fact_texts = set()
    for msg in messages:
        try:
            stmts = json.loads(msg.statements_json or "[]")
        except Exception:
            stmts = []
        for s in stmts:
            txt = (s.get("text") or "").strip()
            if not txt or txt.lower() in seen_fact_texts:
                continue
            seen_fact_texts.add(txt.lower())
            stype = s.get("type", "inference")
            cits = s.get("citations") or []
            entry = {"text": txt, "type": stype, "citations": cits}
            if stype == "documented_fact" and cits:
                verified_facts.append(entry)
            elif stype == "contradiction":
                contradictions.append(entry)
            elif stype == "missing_information":
                missing_evidence.append(entry)
            else:
                ai_interpretations.append(entry)

    # Always include direct timeline contradictions even if user hasn't asked yet
    for ev in timeline:
        if ev.get("conflict"):
            reason = ev.get("conflict_reason") or ev.get("description")
            if reason and reason.lower() not in seen_fact_texts:
                seen_fact_texts.add(reason.lower())
                contradictions.append({
                    "text": reason,
                    "type": "contradiction",
                    "citations": [{
                        "document_name": ev["document_name"],
                        "page_label": ev["page_label"],
                        "chunk_id": ev["chunk_id"],
                        "excerpt": ev["description"],
                    }],
                })

    # If no chat messages exist yet, derive verified facts strictly from top ready chunks
    if not verified_facts and chunks:
        for ch in chunks[:8]:
            doc = next((d for d in docs if d.id == ch.document_id), None)
            if not doc:
                continue
            excerpt = ch.text.strip()[:260] + ("..." if len(ch.text.strip()) > 260 else "")
            verified_facts.append({
                "text": excerpt,
                "type": "documented_fact",
                "citations": [{
                    "document_name": doc.original_name,
                    "page_label": ch.page_label,
                    "chunk_id": ch.id,
                    "excerpt": excerpt,
                }],
            })

    # Optional LLM executive summary strictly grounded in verified chunks (marked as AI interpretation)
    llm_executive_summary = None
    if is_llm_configured() and chunks:
        sample = "\n\n".join(
            f"[{c.id} | {c.document_name} {c.page_label}] {c.text[:450]}" for c in chunks[:10]
        )
        sys_p = (
            "Summarize this fictional forensic case using ONLY the provided excerpts. "
            "Highlight key verified facts, contradictions, and open questions. Return JSON: "
            '{"executive_summary": "...", "open_questions": ["..."]}'
        )
        try:
            raw = call_llm(sys_p, sample, temperature=0.1, json_mode=True, timeout=30.0)
            parsed = extract_json_object(raw)
            if parsed and parsed.get("executive_summary"):
                llm_executive_summary = str(parsed["executive_summary"]).strip()
                ai_interpretations.insert(0, {
                    "text": f"[AI Executive Summary] {llm_executive_summary}",
                    "type": "inference",
                    "citations": [],
                })
                for q in (parsed.get("open_questions") or [])[:5]:
                    if str(q).strip():
                        missing_evidence.append({
                            "text": str(q).strip(),
                            "type": "missing_information",
                            "citations": [],
                        })
        except Exception:
            pass

    if not missing_evidence:
        missing_evidence.append({
            "text": "No additional corroborated external items beyond the uploaded documents were located in this case record.",
            "type": "missing_information",
            "citations": [],
        })

    doc_hashes = [
        {
            "document_name": d.original_name,
            "file_type": d.file_type,
            "category": d.category,
            "page_count": d.page_count,
            "chunk_count": d.chunk_count,
            "status": d.status,
            "sha256": d.sha256,
            "uploaded_at": d.uploaded_at.isoformat(),
        }
        for d in docs
    ]

    return {
        "generated_at": datetime.datetime.utcnow().isoformat(),
        "disclaimer": settings.FICTIONAL_BANNER,
        "case": {
            "id": case.id,
            "case_number": case.case_number,
            "title": case.title,
            "description": case.description,
            "status": case.status,
            "created_at": case.created_at.isoformat(),
        },
        "generation_mode": "llm_assisted" if is_llm_configured() else "retrieval_only",
        "verified_facts": verified_facts[:20],
        "ai_interpretations": ai_interpretations[:12],
        "contradictions": contradictions[:12],
        "missing_evidence": missing_evidence[:12],
        "timeline": timeline[:30],
        "document_hashes": doc_hashes,
        "stats": {
            "document_count": len(docs),
            "chunk_count": len(chunks),
            "timeline_event_count": len(timeline),
            "contradiction_count": len(contradictions),
            "chat_answers_included": len(messages),
        },
    }


def _fmt_cit_labels(citations: list[dict]) -> str:
    if not citations:
        return "No direct chunk citation"
    return ", ".join(
        f"{c.get('document_name', 'doc')} · {c.get('page_label', 'p.?')} ({c.get('chunk_id', '')})"
        for c in citations
    )


def _write_pdf_report(data: dict, out_path: Path) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(out_path), pagesize=letter, leftMargin=44, rightMargin=44, topMargin=44, bottomMargin=44)
    styles = getSampleStyleSheet()

    banner_s = ParagraphStyle("B", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#b45309"), spaceAfter=8)
    h1_s = ParagraphStyle("H1", parent=styles["Title"], fontSize=16, textColor=colors.HexColor("#0f172a"), spaceAfter=4)
    h2_s = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=12, textColor=colors.HexColor("#1e293b"), spaceBefore=12, spaceAfter=6)
    body_s = ParagraphStyle("Body", parent=styles["Normal"], fontSize=9, leading=13, spaceAfter=5)
    cit_s = ParagraphStyle("Cit", parent=styles["Normal"], fontSize=7.8, textColor=colors.HexColor("#475569"), leftIndent=10, spaceAfter=6)

    def esc(val: str) -> str:
        return str(val).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    story = [
        Paragraph(esc(data["disclaimer"]), banner_s),
        Paragraph(f"ForensicQuery Investigation Report", h1_s),
        Paragraph(
            f"<b>Case:</b> {esc(data['case']['title'])} ({esc(data['case']['case_number'] or 'N/A')}) | "
            f"<b>Status:</b> {esc(data['case']['status'].upper())} | "
            f"<b>Generated:</b> {esc(data['generated_at'][:19])} UTC | "
            f"<b>Mode:</b> {esc(data['generation_mode'])}",
            body_s,
        ),
        Paragraph(esc(data["case"]["description"]), body_s),
        Spacer(1, 6),
    ]

    # Section 1: Verified Document Facts
    story.append(Paragraph("1. Verified Document Facts (Direct Citations)", h2_s))
    if not data["verified_facts"]:
        story.append(Paragraph("No cited document facts recorded yet.", body_s))
    for i, item in enumerate(data["verified_facts"], 1):
        story.append(Paragraph(f"<b>{i}.</b> {esc(item['text'])}", body_s))
        story.append(Paragraph(f"Sources: {esc(_fmt_cit_labels(item['citations']))}", cit_s))

    # Section 2: AI-Generated Interpretations
    story.append(Paragraph("2. AI-Generated Interpretations &amp; Inferences (Verify Independently)", h2_s))
    if not data["ai_interpretations"]:
        story.append(Paragraph("None recorded (either Retrieval-Only Mode or no inferred statements logged).", body_s))
    for i, item in enumerate(data["ai_interpretations"], 1):
        story.append(Paragraph(f"<b>{i}.</b> {esc(item['text'])}", body_s))
        if item.get("citations"):
            story.append(Paragraph(f"Referenced chunks: {esc(_fmt_cit_labels(item['citations']))}", cit_s))

    # Section 3: Contradictions
    story.append(Paragraph("3. Detected Contradictions &amp; Conflicting Evidence", h2_s))
    if not data["contradictions"]:
        story.append(Paragraph("No contradictions flagged in current evidence.", body_s))
    for i, item in enumerate(data["contradictions"], 1):
        story.append(Paragraph(f"<b>{i}.</b> {esc(item['text'])}", body_s))
        story.append(Paragraph(f"Sources: {esc(_fmt_cit_labels(item['citations']))}", cit_s))

    # Section 4: Missing Evidence
    story.append(Paragraph("4. Missing Evidence &amp; Open Questions", h2_s))
    for i, item in enumerate(data["missing_evidence"], 1):
        story.append(Paragraph(f"<b>{i}.</b> {esc(item['text'])}", body_s))

    # Section 5: Timeline
    story.append(Paragraph("5. Extracted Chronological Timeline", h2_s))
    if data["timeline"]:
        t_rows = [["Timestamp", "Source", "Conflict", "Extracted Event"]]
        for ev in data["timeline"][:20]:
            t_rows.append([
                ev["display_timestamp"],
                f"{ev['document_name']}\n{ev['page_label']}",
                "CONFLICT" if ev["conflict"] else "-",
                Paragraph(esc(ev["description"][:140]), ParagraphStyle("TC", fontSize=7.2, leading=9)),
            ])
        tbl = Table(t_rows, colWidths=[82, 118, 48, 270], repeatRows=1)
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 7.2),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ]))
        story.append(tbl)
    else:
        story.append(Paragraph("No dated timeline entries extracted.", body_s))

    # Section 6: SHA-256 Hash Integrity Manifest
    story.append(Paragraph("6. Document SHA-256 Integrity Manifest", h2_s))
    h_rows = [["Document", "Type", "Pages", "Chunks", "SHA-256 Hash"]]
    for d in data["document_hashes"]:
        h_rows.append([
            Paragraph(esc(d["document_name"]), ParagraphStyle("HD", fontSize=7.0, leading=8.5)),
            d["file_type"],
            str(d["page_count"]),
            str(d["chunk_count"]),
            Paragraph(esc(d["sha256"]), ParagraphStyle("HH", fontSize=6.2, leading=7.5)),
        ])
    htbl = Table(h_rows, colWidths=[135, 38, 34, 38, 273], repeatRows=1)
    htbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 7.0),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(htbl)

    doc.build(story)


def _write_docx_report(data: dict, out_path: Path) -> None:
    from docx import Document as DocxDoc

    out_path.parent.mkdir(parents=True, exist_ok=True)
    d = DocxDoc()
    p_ban = d.add_paragraph(data["disclaimer"])
    p_ban.runs[0].bold = True

    d.add_heading("ForensicQuery Investigation Report", level=0)
    d.add_paragraph(
        f"Case: {data['case']['title']} ({data['case']['case_number'] or 'N/A'})\n"
        f"Status: {data['case']['status'].upper()} | Generated: {data['generated_at'][:19]} UTC | "
        f"Mode: {data['generation_mode']}\n"
        f"Description: {data['case']['description']}"
    )

    def add_section(heading: str, items: list[dict], empty_msg: str):
        d.add_heading(heading, level=1)
        if not items:
            d.add_paragraph(empty_msg)
            return
        for idx, item in enumerate(items, 1):
            p = d.add_paragraph()
            p.add_run(f"{idx}. ").bold = True
            p.add_run(item["text"])
            if item.get("citations"):
                pc = d.add_paragraph(f"   Sources: {_fmt_cit_labels(item['citations'])}")
                pc.runs[0].italic = True

    add_section(
        "1. Verified Document Facts (Direct Citations)",
        data["verified_facts"],
        "No cited document facts recorded yet.",
    )
    add_section(
        "2. AI-Generated Interpretations & Inferences (Verify Independently)",
        data["ai_interpretations"],
        "None recorded (Retrieval-Only Mode or no inferred statements logged).",
    )
    add_section(
        "3. Detected Contradictions & Conflicting Evidence",
        data["contradictions"],
        "No contradictions flagged.",
    )
    add_section(
        "4. Missing Evidence & Open Questions",
        data["missing_evidence"],
        "No missing evidence notes recorded.",
    )

    d.add_heading("5. Extracted Chronological Timeline", level=1)
    if data["timeline"]:
        table = d.add_table(rows=1, cols=4)
        hdr = table.rows[0].cells
        hdr[0].text, hdr[1].text, hdr[2].text, hdr[3].text = "Timestamp", "Source", "Flag", "Event"
        for ev in data["timeline"][:25]:
            row = table.add_row().cells
            row[0].text = ev["display_timestamp"]
            row[1].text = f"{ev['document_name']} ({ev['page_label']})"
            row[2].text = "CONFLICT" if ev["conflict"] else "-"
            row[3].text = ev["description"]
    else:
        d.add_paragraph("No dated timeline entries extracted.")

    d.add_heading("6. Document SHA-256 Integrity Manifest", level=1)
    htable = d.add_table(rows=1, cols=4)
    hh = htable.rows[0].cells
    hh[0].text, hh[1].text, hh[2].text, hh[3].text = "Document", "Category", "Pages/Chunks", "SHA-256"
    for doc_item in data["document_hashes"]:
        row = htable.add_row().cells
        row[0].text = doc_item["document_name"]
        row[1].text = doc_item["category"]
        row[2].text = f"{doc_item['page_count']} / {doc_item['chunk_count']}"
        row[3].text = doc_item["sha256"]

    d.save(str(out_path))


def generate_case_report(db: Session, case: Case, user_id: str | None, title: str | None = None) -> Report:
    data = _gather_report_data(db, case)
    report_title = title or f"{case.case_number or case.title[:20]} Investigation Summary"
    stamp = datetime.datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    case_rep_dir = settings.REPORTS_DIR / case.id
    pdf_path = case_rep_dir / f"report_{stamp}.pdf"
    docx_path = case_rep_dir / f"report_{stamp}.docx"

    _write_pdf_report(data, pdf_path)
    _write_docx_report(data, docx_path)

    report = Report(
        case_id=case.id,
        title=report_title,
        summary_json=json.dumps(data),
        pdf_path=str(pdf_path),
        docx_path=str(docx_path),
        generated_by=user_id,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report
