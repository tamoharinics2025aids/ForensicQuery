"""Plain Python chunker (~500 tokens with ~80 token overlap) with date/time detection."""
from dataclasses import dataclass
import hashlib
import re
from typing import Optional

from ..config import settings
from .extractor import ExtractedPage

# Approximate 4 characters per token for English forensic text
CHARS_PER_TOKEN = 4

DATE_PATTERNS = [
    re.compile(r"\b(\d{4}-\d{2}-\d{2})\b"),
    re.compile(r"\b(\d{1,2}/\d{1,2}/\d{4})\b"),
    re.compile(
        r"\b((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4})\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\s+\d{4})\b",
        re.IGNORECASE,
    ),
]

TIME_PATTERN = re.compile(
    r"\b((?:0?[1-9]|1[0-2]):[0-5]\d\s*(?:AM|PM|am|pm)|(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?)\b"
)


@dataclass
class ChunkRecord:
    id: str
    case_id: str
    document_id: str
    document_name: str
    page_number: int
    page_label: str
    char_start: int
    char_end: int
    text: str
    detected_date: Optional[str]
    detected_time: Optional[str]
    category: str


def detect_first_date(text: str) -> Optional[str]:
    for pat in DATE_PATTERNS:
        m = pat.search(text)
        if m:
            return m.group(1).strip()
    return None


def detect_first_time(text: str) -> Optional[str]:
    m = TIME_PATTERN.search(text)
    return m.group(1).strip() if m else None


def _make_chunk_id(document_id: str, page_number: int, idx: int, text: str) -> str:
    short_doc = document_id.replace("-", "")[:8]
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:6]
    return f"chk_{short_doc}_p{page_number}_{idx}_{digest}"


def chunk_pages(
    pages: list[ExtractedPage],
    case_id: str,
    document_id: str,
    document_name: str,
    category: str = "other",
) -> list[ChunkRecord]:
    """
    Chunk extracted pages strictly within a single document.
    Targets ~CHUNK_TARGET_TOKENS (~2000 chars) with ~CHUNK_OVERLAP_TOKENS (~320 chars) overlap.
    Preserves exact page number, page label, and character offsets inside each page.
    """
    target_chars = max(400, settings.CHUNK_TARGET_TOKENS * CHARS_PER_TOKEN)
    overlap_chars = max(0, min(target_chars // 2, settings.CHUNK_OVERLAP_TOKENS * CHARS_PER_TOKEN))

    chunks: list[ChunkRecord] = []
    for page in pages:
        text = page.text
        if not text.strip():
            continue
        length = len(text)
        start = 0
        local_idx = 0

        while start < length:
            end = min(start + target_chars, length)
            if end < length:
                # Prefer clean boundary near end of window
                for sep in ("\n\n", "\n", ". ", " "):
                    pos = text.rfind(sep, start + target_chars // 2, end)
                    if pos != -1:
                        end = pos + (1 if sep == ". " else len(sep))
                        break

            piece = text[start:end].strip()
            if piece:
                local_offset = text.find(piece, start, end)
                char_start = local_offset if local_offset != -1 else start
                char_end = char_start + len(piece)
                chunks.append(
                    ChunkRecord(
                        id=_make_chunk_id(document_id, page.page_number, local_idx, piece),
                        case_id=case_id,
                        document_id=document_id,
                        document_name=document_name,
                        page_number=page.page_number,
                        page_label=page.page_label,
                        char_start=char_start,
                        char_end=char_end,
                        text=piece,
                        detected_date=detect_first_date(piece),
                        detected_time=detect_first_time(piece),
                        category=category,
                    )
                )
                local_idx += 1

            if end >= length:
                break
            next_start = max(start + 1, end - overlap_chars)
            # Align overlap start cleanly to a word boundary when possible
            space_pos = text.find(" ", next_start, min(next_start + 80, end))
            if space_pos != -1:
                next_start = space_pos + 1
            start = next_start

    return chunks
