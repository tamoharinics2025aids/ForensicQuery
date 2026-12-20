# ForensicQuery – Ask Questions Across Evidence (FOR06)

> **FICTIONAL DATA ONLY – SIMULATION. Not real evidence or legal advice.**

ForensicQuery is a retrieval-based AI investigation assistant built over **fictional** case documents. It answers investigator questions strictly from retrieved evidence with verified citations and highlighted excerpts, flags contradictions across sources, and abstains cleanly (`"Insufficient evidence found in the uploaded documents."`) when evidence is insufficient.

---

## Key Architecture & Features

- **Phase 1 — Core RAG (No LangChain)**
  - Multi-file drag-and-drop upload: **PDF** (PyMuPDF real pages), **DOCX** (virtual ~3000-char pages), **TXT**, **CSV** (row ranges), **JSON** (key paths), and **PNG/JPG** (optional Tesseract OCR — gracefully reports `"OCR unavailable on this server"` if Tesseract is absent).
  - Live ingestion stages: `Uploading → Extracting → Chunking → Embedding → Ready / Failed`.
  - Chunking: ~500 tokens (~2000 chars) with ~80 token overlap, never crossing documents, with detected date/time metadata.
  - Integrity verification: real **SHA-256** hash computed on upload and re-verified from disk on demand.
  - Vector Store: **ChromaDB** (persistent) + **all-MiniLM-L6-v2** embeddings (`sentence-transformers` primary, direct ONNX Runtime fallback with identical 384-dim embeddings) + SQLite SHA-256 embedding cache.
  - Hybrid retrieval: Semantic cosine search + **BM25** (`rank-bm25`), strictly isolated by `case_id`.
  - **Hard Abstention Guard**: If `best_semantic_score < MIN_SIMILARITY`, returns `"Insufficient evidence found in the uploaded documents."` **WITHOUT calling the LLM**.
  - **Strict Citation Verification**: Every cited `chunk_id` is verified against the retrieved set for this case; invalid IDs are dropped, and uncited `documented_fact` statements are downgraded to `inference`. Page numbers and document names always come from stored metadata.
  - **Honest RETRIEVAL-ONLY MODE**: When `LLM_API_KEY` is unset, returns verified excerpts and sources with a clear banner instead of fabricating AI answers.

- **Phase 2 — Credibility & Platform Features**
  - JWT auth + bcrypt password hashing + 4 enforced backend roles: `Admin`, `Lead Investigator`, `Investigator`, `Reviewer` (read-only).
  - Built-in **20-question Evaluation Benchmark** for `UT-2026-014` (answer accuracy, citation correctness, abstention rate, false-abstention rate, latency).
  - **Evidence Explorer**: filter by keyword, category, document, date + normalized **Timeline** with automatic witness conflict flagging.
  - **PDF (reportlab) & DOCX (python-docx) Reports**: separates *Verified document facts* from *AI-generated interpretations*, includes contradictions, missing evidence, timeline, fictional disclaimer, and document SHA-256 manifest.
  - **Audit Log** (Admin/Lead only) with filtering.
  - **Dashboard** with totals, Recharts visualizations, recent investigations, and activity.

- **Phase 3 — Advanced Features**
  - **Voice Assistant** (browser Web Speech API): editable transcript before submit, Play/Pause/Resume/Stop/Replay TTS with voice & speed selector, English / Tamil (`ta-IN`) / Hindi (`hi-IN`) with graceful fallback.
  - **Interactive Relationship Graph** (`react-force-graph-2d`): solid green lines = extracted relationships (cited), dashed amber lines = inferred/hypothesis relationships. Clicking any node or edge opens the source excerpt drawer.

---

## Fictional Demo Accounts

Seeded automatically on startup:

| Role | Email | Password | Permissions |
| --- | --- | --- | --- |
| **Admin** | `admin@forensicquery.sim` | `Admin@123` | Everything + user role management |
| **Lead Investigator** | `lead@forensicquery.sim` | `Lead@123` | Create/edit/delete own cases, upload, chat, reports, assign members, audit log |
| **Investigator** | `investigator@forensicquery.sim` | `Inv@123` | Upload, chat, reports on assigned cases |
| **Reviewer** | `reviewer@forensicquery.sim` | `Rev@123` | Read-only (view docs, chat history, reports) |

Demo Cases seeded automatically with **real files** on disk:
1. **University Laptop Theft – Case UT-2026-014** (2 PDFs, 2 DOCX, 2 TXT, 1 CSV, 1 JSON) — deliberate contradiction on exit time (`6:40 PM` vs `7:25 PM`), jacket color (`dark green hooded jacket` vs `bright red windbreaker`), and exit route (`North Stairwell` vs `South Elevator`). Zero data about CCTV, serial number, or fingerprints.
2. **Office Equipment Audit – Case OA-2026-003** (TXT + CSV) — isolated secondary case (`COBALT-LEDGER-77`).

---

## Local Setup & Run

### 1. Environment Variables
Copy `.env.example` to `.env` and optionally set an LLM key:
```bash
cp .env.example .env
```
Key variables:
- `LLM_PROVIDER`: `gemini` | `groq` | `openai-compatible`
- `LLM_API_KEY`: leave empty for honest **RETRIEVAL-ONLY MODE**
- `LLM_MODEL`: e.g., `gemini-2.0-flash` or `llama-3.3-70b-versatile`
- `LLM_BASE_URL`: required only if `LLM_PROVIDER=openai-compatible`
- `MIN_SIMILARITY`: cosine threshold for hard abstention (default `0.32`)
- `RAG_TOP_K`: chunks retrieved (default `8`)
- `HYBRID_BM25_WEIGHT`: BM25 blend weight (default `0.35`)
- `JWT_SECRET`: change in production!
- `TESSERACT_CMD`: optional explicit path to `tesseract` binary

### 2. Backend (FastAPI)
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
Health check: `http://localhost:8000/health` (shows LLM status, vector DB status, OCR availability).

### 3. Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 4. Docker Deployment
```bash
docker compose up --build
```
- Frontend: `http://localhost:5173`
- Backend: `http://localhost:8000`

---

## Running Tests & Evaluation

### Automated Backend Test Suite
Tests strict case isolation (`UT-2026-014` vs `OA-2026-003`), hard abstention guard, citation verification/downgrading, RBAC enforcement, and SHA-256 integrity checking:
```bash
python -m pytest backend/tests/test_isolation_and_rag.py -v
```

### 20-Question Benchmark Evaluation
In the UI, select **University Laptop Theft – Case UT-2026-014**, open **Evaluation**, and click **Run Evaluation** (or `POST /api/cases/{case_id}/evaluation/run`).

---

## 8-Step Demo Flow (Under 5 Minutes)

1. **Log in**: Visit `http://localhost:5173`, click the **Lead Inv.** quick-fill button (`lead@forensicquery.sim` / `Lead@123`), and sign in. Notice the permanent fictional simulation banner across every page.
2. **Open demo case**: Navigate to **Cases** and click **Open** on **University Laptop Theft – Case UT-2026-014**. Review the 8 real evidence files (2 PDFs, 2 DOCX, 2 TXT, 1 CSV, 1 JSON) and click **Verify integrity** on one file to see live SHA-256 `MATCH`.
3. **Ask a normal question**: Open **AI Chat** and ask: *"What model and color was the stolen laptop, and who reported it?"* — inspect the statement badges and scores inside **Retrieval details**.
4. **Ask a contradiction question**: Ask: *"Do witness statements contradict each other about the time, jacket, or exit direction?"* — see both `6:40 PM` (dark green jacket, North Stairwell) and `7:25 PM` (bright red windbreaker, South Elevator) cited side by side.
5. **Ask an unanswerable question (abstention)**: Ask: *"What does the CCTV footage show in the hallway outside Room 204?"* — observe the **Hard Abstention Guard** returning `"Insufficient evidence found in the uploaded documents."` without inventing facts.
6. **Open a citation**: Click any citation chip (e.g., `UT014_Incident_Report.pdf · p.1`) to open the side drawer showing the highlighted excerpt inside the full stored page text, SHA-256 hash, and upload timestamp.
7. **Show Timeline & Relationship Graph**: Open **Evidence Explorer**, switch to **Timeline** to see the flagged time conflict (`18:40` vs `19:25`), then switch to **Relationship Graph** to click nodes/edges (solid = extracted, dashed = inference).
8. **Run Evaluation & Download Report**: Open **Evaluation** → click **Run Evaluation** (20 questions). Then open **Reports** → click **Generate PDF & DOCX** and download both reports showing verified facts, AI interpretations, contradictions, timeline, and the SHA-256 manifest.
