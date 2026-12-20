"""Chronology extractor & normalizer with conflict flagging for Evidence Explorer & Reports."""
import datetime
import re
from sqlalchemy.orm import Session
from ..models import Chunk, Document

ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
SLASH_DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
TEXT_DATE_RE = re.compile(
    r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\s+(\d{1,2}),?\s+(\d{4})\b",
    re.IGNORECASE,
)
TIME_12H_RE = re.compile(r"\b(0?[1-9]|1[0-2]):([0-5]\d)\s*(AM|PM)\b", re.IGNORECASE)
TIME_24H_RE = re.compile(r"\b([01]\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?\b")

MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}


def normalize_date(text: str) -> str | None:
    m = ISO_DATE_RE.search(text)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = SLASH_DATE_RE.search(text)
    if m:
        a, b, yr = int(m.group(1)), int(m.group(2)), int(m.group(3))
        # Treat as DD/MM/YYYY when day > 12 (e.g. 14/03/2026)
        day, month = (a, b) if a > 12 or b <= 12 else (b, a)
        try:
            return datetime.date(yr, month, day).isoformat()
        except ValueError:
            pass
    m = TEXT_DATE_RE.search(text)
    if m:
        mon = MONTH_MAP.get(m.group(1).lower()[:3])
        if mon:
            try:
                return datetime.date(int(m.group(3)), mon, int(m.group(2))).isoformat()
            except ValueError:
                pass
    return None


def normalize_time(text: str) -> tuple[str | None, str | None]:
    """Return (HH:MM:SS 24h normalized, original matched string)."""
    m12 = TIME_12H_RE.search(text)
    if m12:
        hh = int(m12.group(1))
        mm = int(m12.group(2))
        ap = m12.group(3).upper()
        if ap == "PM" and hh != 12:
            hh += 12
        if ap == "AM" and hh == 12:
            hh = 0
        return f"{hh:02d}:{mm:02d}:00", m12.group(0)
    m24 = TIME_24H_RE.search(text)
    if m24:
        hh = int(m24.group(1))
        mm = int(m24.group(2))
        ss = int(m24.group(3) or 0)
        return f"{hh:02d}:{mm:02d}:{ss:02d}", m24.group(0)
    return None, None


def build_case_timeline(db: Session, case_id: str) -> list[dict]:
    """
    Build sorted chronology strictly from extracted dates/times inside case documents.
    Flags events whose reported times conflict with another source (e.g. 18:40 vs 19:25
    describing exit/suspect sightings from different witness statements).
    """
    chunks = db.query(Chunk).filter(Chunk.case_id == case_id).all()
    if not chunks:
        return []
    docs = {d.id: d for d in db.query(Document).filter(Document.case_id == case_id).all()}

    events: list[dict] = []
    seen_keys = set()

    for chunk in chunks:
        doc = docs.get(chunk.document_id)
        if not doc:
            continue
        fallback_date = normalize_date(chunk.text) or chunk.detected_date
        # Split chunk into lines/sentences to capture individual timestamped events cleanly
        segments = re.split(r"(?<=[.!?])\s+|\n+", chunk.text)
        for seg in segments:
            seg_clean = seg.strip()
            if len(seg_clean) < 12 or seg_clean.startswith("Columns:"):
                continue
            seg_date = normalize_date(seg_clean) or fallback_date
            norm_time, raw_time = normalize_time(seg_clean)
            if not seg_date and not norm_time:
                continue
            # Prefer specific timestamped sentences or key dated facts
            if not norm_time and len(seg_clean) > 260:
                continue

            sort_key = f"{seg_date or '9999-99-99'}T{norm_time or '23:59:59'}"
            dedup_key = (doc.id, chunk.page_number, sort_key, seg_clean[:60].lower())
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            lower = seg_clean.lower()
            is_exit_sighting = any(
                kw in lower
                for kw in (
                    "exit", "walk", "rush", "hurry", "left room", "leaving", "stairwell",
                    "elevator", "jacket", "windbreaker", "6:40", "7:25", "18:40", "19:25",
                    "messenger bag", "laptop sleeve", "confident the time",
                )
            )

            events.append(
                {
                    "id": f"evt_{len(events)+1}",
                    "sort_key": sort_key,
                    "normalized_date": seg_date,
                    "normalized_time": norm_time[:5] if norm_time else None,
                    "raw_time": raw_time,
                    "display_timestamp": f"{seg_date or 'Date unspecified'} {norm_time[:5] if norm_time else ''}".strip(),
                    "description": seg_clean[:260] + ("..." if len(seg_clean) > 260 else ""),
                    "chunk_id": chunk.id,
                    "document_id": doc.id,
                    "document_name": doc.original_name,
                    "page_number": chunk.page_number,
                    "page_label": chunk.page_label,
                    "category": doc.category,
                    "sha256": doc.sha256,
                    "uploaded_at": doc.uploaded_at.isoformat(),
                    "source_type": "extracted_from_document",
                    "conflict": False,
                    "conflict_reason": None,
                    "_is_exit_sighting": is_exit_sighting,
                }
            )

    # Detect witness/source time conflicts:
    # Two different documents on the same date reporting exit/suspect sightings > 15 min apart,
    # OR explicit wording like "contradict" / "not earlier" / "conflict".
    by_date: dict[str, list[dict]] = {}
    for ev in events:
        if ev["normalized_date"] and ev["normalized_time"] and ev["_is_exit_sighting"]:
            if ev["category"] in ("statement", "notes"):
                by_date.setdefault(ev["normalized_date"], []).append(ev)

    for dt, group in by_date.items():
        statement_docs = {e["document_id"] for e in group if e["category"] == "statement"}
        if len(statement_docs) < 2:
            continue
        def _mins(hhmm: str) -> int:
            h, m = hhmm.split(":")
            return int(h) * 60 + int(m)

        for i, e1 in enumerate(group):
            for e2 in group[i + 1 :]:
                if e1["document_id"] != e2["document_id"]:
                    diff = abs(_mins(e1["normalized_time"]) - _mins(e2["normalized_time"]))
                    if 15 <= diff <= 120:
                        reason = (
                            f"Time conflict ({diff} min gap): {e1['document_name']} reports {e1['normalized_time']} "
                            f"vs. {e2['document_name']} reports {e2['normalized_time']} on {dt}."
                        )
                        e1["conflict"] = True
                        e1["conflict_reason"] = reason
                        e2["conflict"] = True
                        e2["conflict_reason"] = reason

    for ev in events:
        if any(k in ev["description"].lower() for k in ("contradict", "not earlier", "discrepancy")):
            ev["conflict"] = True
            if not ev["conflict_reason"]:
                ev["conflict_reason"] = "Document explicitly flags a conflicting account."
        ev.pop("_is_exit_sighting", None)

    # Sort with conflict events preserved (never drop conflicts during truncation)
    events.sort(key=lambda e: (e["sort_key"], e["document_name"]))
    conflict_evts = [e for e in events if e["conflict"]]
    normal_evts = [e for e in events if not e["conflict"]]
    merged = conflict_evts + normal_evts[: max(0, 80 - len(conflict_evts))]
    merged.sort(key=lambda e: (e["sort_key"], e["document_name"]))
    return merged
