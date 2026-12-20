"""Document text extraction with real page preservation and optional OCR."""
import csv
import hashlib
import io
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from ..config import settings

VIRTUAL_PAGE_CHARS = 3000
CSV_ROWS_PER_PAGE = 25


@dataclass
class ExtractedPage:
    page_number: int
    page_label: str
    text: str


@dataclass
class OCRStatus:
    available: bool
    reason: str
    tesseract_path: Optional[str] = None


def check_ocr_status() -> OCRStatus:
    """Detect whether pytesseract, Pillow, and the Tesseract binary are available."""
    try:
        import pytesseract  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError as exc:
        return OCRStatus(available=False, reason=f"OCR library missing: {exc}")

    # Check configured path, PATH, and standard Windows install locations
    candidates = []
    if settings.TESSERACT_CMD:
        candidates.append(settings.TESSERACT_CMD)
    which_path = shutil.which("tesseract")
    if which_path:
        candidates.append(which_path)
    candidates.extend([
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        "/usr/bin/tesseract",
        "/usr/local/bin/tesseract",
    ])

    for path in candidates:
        if path and os.path.isfile(path):
            import pytesseract
            pytesseract.pytesseract.tesseract_cmd = path
            return OCRStatus(
                available=True,
                reason="Tesseract OCR ready",
                tesseract_path=path,
            )

    return OCRStatus(
        available=False,
        reason="OCR unavailable on this server (Tesseract binary not found).",
    )


def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a file on disk."""
    hasher = hashlib.sha256()
    with open(file_path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            hasher.update(block)
    return hasher.hexdigest()


def detect_file_type(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        return "pdf"
    if ext in (".docx",):
        return "docx"
    if ext in (".txt", ".md", ".log"):
        return "txt"
    if ext == ".csv":
        return "csv"
    if ext == ".json":
        return "json"
    if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"):
        return "image"
    return "unsupported"


def _split_virtual_pages(text: str, prefix: str = "p.") -> list[ExtractedPage]:
    """Split long plain text into virtual pages of ~3000 characters on paragraph/line boundaries."""
    cleaned = text.strip()
    if not cleaned:
        return []
    pages: list[ExtractedPage] = []
    start = 0
    page_num = 1
    length = len(cleaned)
    while start < length:
        end = min(start + VIRTUAL_PAGE_CHARS, length)
        if end < length:
            # Prefer breaking on double newline, single newline, or space
            for sep in ("\n\n", "\n", " "):
                pos = cleaned.rfind(sep, start + VIRTUAL_PAGE_CHARS // 2, end)
                if pos != -1:
                    end = pos + len(sep)
                    break
        segment = cleaned[start:end].strip()
        if segment:
            pages.append(ExtractedPage(page_number=page_num, page_label=f"{prefix}{page_num}", text=segment))
            page_num += 1
        start = end
    return pages


def _ocr_image_bytes(image_bytes: bytes) -> str:
    ocr = check_ocr_status()
    if not ocr.available:
        raise RuntimeError("OCR unavailable on this server")
    import pytesseract
    from PIL import Image
    img = Image.open(io.BytesIO(image_bytes))
    return pytesseract.image_to_string(img).strip()


def extract_document(file_path: Path, file_type: str) -> list[ExtractedPage]:
    """Extract text and preserve real page/row/path metadata."""
    if file_type == "pdf":
        return _extract_pdf(file_path)
    if file_type == "docx":
        return _extract_docx(file_path)
    if file_type == "txt":
        return _extract_txt(file_path)
    if file_type == "csv":
        return _extract_csv(file_path)
    if file_type == "json":
        return _extract_json(file_path)
    if file_type == "image":
        return _extract_image(file_path)
    raise ValueError(f"Unsupported file type: {file_type}")


def _extract_pdf(file_path: Path) -> list[ExtractedPage]:
    import fitz  # PyMuPDF

    pages: list[ExtractedPage] = []
    ocr_status = None
    doc = fitz.open(str(file_path))
    scanned_without_ocr = 0
    try:
        for idx, page in enumerate(doc):
            page_num = idx + 1
            text = (page.get_text("text") or "").strip()
            if len(text) < 20:
                # Attempt OCR for scanned PDF page
                if ocr_status is None:
                    ocr_status = check_ocr_status()
                if ocr_status.available:
                    try:
                        pix = page.get_pixmap(dpi=200)
                        ocr_text = _ocr_image_bytes(pix.tobytes("png"))
                        if ocr_text:
                            text = ocr_text
                    except Exception:
                        pass
                else:
                    scanned_without_ocr += 1
            if text:
                pages.append(ExtractedPage(page_number=page_num, page_label=f"p.{page_num}", text=text))
    finally:
        doc.close()

    if not pages:
        if scanned_without_ocr > 0:
            raise RuntimeError("OCR unavailable on this server — scanned PDF contains no extractable text.")
        raise RuntimeError("No readable text could be extracted from the PDF.")
    return pages


def _extract_docx(file_path: Path) -> list[ExtractedPage]:
    from docx import Document as DocxDocument

    doc = DocxDocument(str(file_path))
    blocks: list[str] = []
    for p in doc.paragraphs:
        if p.text.strip():
            blocks.append(p.text.strip())
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip().replace("\n", " ") for c in row.cells]
            if any(cells):
                blocks.append(" | ".join(cells))
    full_text = "\n\n".join(blocks)
    pages = _split_virtual_pages(full_text)
    if not pages:
        raise RuntimeError("DOCX file contains no readable text.")
    return pages


def _extract_txt(file_path: Path) -> list[ExtractedPage]:
    raw = file_path.read_bytes()
    text = None
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise RuntimeError("Could not decode text file encoding.")
    pages = _split_virtual_pages(text)
    if not pages:
        raise RuntimeError("Text file is empty.")
    return pages


def _extract_csv(file_path: Path) -> list[ExtractedPage]:
    raw = file_path.read_text(encoding="utf-8-sig", errors="replace")
    reader = list(csv.reader(io.StringIO(raw)))
    if not reader:
        raise RuntimeError("CSV file is empty.")
    header = reader[0]
    rows = reader[1:]
    if not rows:
        return [ExtractedPage(page_number=1, page_label="rows 1-1", text=" | ".join(header))]

    pages: list[ExtractedPage] = []
    page_num = 1
    for i in range(0, len(rows), CSV_ROWS_PER_PAGE):
        batch = rows[i : i + CSV_ROWS_PER_PAGE]
        row_start = i + 2  # 1-based accounting for header row
        row_end = row_start + len(batch) - 1
        lines = [f"Columns: {' | '.join(header)}"]
        for offset, row in enumerate(batch):
            r_num = row_start + offset
            pairs = [f"{header[j] if j < len(header) else f'col_{j}'}: {val}" for j, val in enumerate(row)]
            lines.append(f"Row {r_num}: " + " ; ".join(pairs))
        pages.append(
            ExtractedPage(
                page_number=page_num,
                page_label=f"rows {row_start}-{row_end}",
                text="\n".join(lines),
            )
        )
        page_num += 1
    return pages


def _extract_json(file_path: Path) -> list[ExtractedPage]:
    raw = file_path.read_text(encoding="utf-8-sig", errors="replace")
    data = json.loads(raw)
    pages: list[ExtractedPage] = []
    if isinstance(data, dict):
        page_num = 1
        for key, value in data.items():
            pretty = json.dumps({key: value}, indent=2, ensure_ascii=False)
            # If single key is huge, split while keeping path label
            if len(pretty) > VIRTUAL_PAGE_CHARS:
                sub = _split_virtual_pages(pretty, prefix=f"$.{key} p.")
                for s in sub:
                    s.page_number = page_num
                    pages.append(s)
                    page_num += 1
            else:
                pages.append(
                    ExtractedPage(page_number=page_num, page_label=f"$.{key}", text=pretty)
                )
                page_num += 1
    elif isinstance(data, list):
        batch_size = 10
        page_num = 1
        for i in range(0, len(data), batch_size):
            batch = data[i : i + batch_size]
            label = f"$[{i}:{i + len(batch) - 1}]"
            pretty = json.dumps(batch, indent=2, ensure_ascii=False)
            pages.append(ExtractedPage(page_number=page_num, page_label=label, text=pretty))
            page_num += 1
    else:
        pages.append(ExtractedPage(page_number=1, page_label="$", text=str(data)))

    if not pages:
        raise RuntimeError("JSON file is empty.")
    return pages


def _extract_image(file_path: Path) -> list[ExtractedPage]:
    ocr = check_ocr_status()
    if not ocr.available:
        raise RuntimeError("OCR unavailable on this server")
    text = _ocr_image_bytes(file_path.read_bytes())
    if not text:
        raise RuntimeError("OCR ran successfully, but no readable text was detected in the image.")
    return _split_virtual_pages(text)
