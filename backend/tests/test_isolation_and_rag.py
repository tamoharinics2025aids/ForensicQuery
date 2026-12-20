"""
Automated verification tests for ForensicQuery:
1. Strict case isolation (Case UT-2026-014 NEVER returns chunks from Case OA-2026-003)
2. Hard Abstention Guard (returns exact abstention message on out-of-evidence questions)
3. Strict Citation Verification (drops invalid chunk_ids, downgrades uncited documented_fact -> inference)
4. SHA-256 integrity verification
5. Auth / RBAC enforcement (reviewer read-only, audit log admin/lead only, case ownership isolation)
"""
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.config import settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Case  # noqa: E402
from app.services.rag import retrieve_evidence, run_rag_pipeline, verify_and_format_statements  # noqa: E402


def _login(client: TestClient, email: str, password: str) -> str:
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_case_isolation_strict():
    """Querying Case A (UT-2026-014) for Case B's secret terms MUST return zero Case B chunks."""
    with TestClient(app) as client:
        db = SessionLocal()
        try:
            case_a = db.query(Case).filter(Case.case_number == "UT-2026-014").first()
            case_b = db.query(Case).filter(Case.case_number == "OA-2026-003").first()
            assert case_a and case_b, "Demo cases must be seeded"

            secret_queries = [
                "COBALT-LEDGER-77",
                "Harborview Annex Floor 5 Zebra DS2208 barcode scanners Thomas Blake",
                "HVA-MON-992 Dell UltraSharp monitor",
            ]
            for q in secret_queries:
                hits, _ = retrieve_evidence(db, case_a.id, q, top_k=8, use_hybrid=True)
                for h in hits:
                    assert "COBALT-LEDGER-77" not in h["text"], "LEAKED Case B codeword into Case A!"
                    assert "Harborview" not in h["text"], "LEAKED Case B location into Case A!"
                    assert "OA003" not in h["document_name"], "LEAKED Case B doc into Case A!"

                # Double-check Case B DOES find its own data
                hits_b, best_b = retrieve_evidence(db, case_b.id, q, top_k=4, use_hybrid=True)
                assert hits_b and any("OA003" in h["document_name"] for h in hits_b) and best_b > 0.25, (
                    f"Case B should match its own query: {q} (got {best_b})"
                )
        finally:
            db.close()


def test_hard_abstention_guard():
    """Questions clearly outside uploaded evidence trigger exact abstention."""
    with TestClient(app) as client:
        db = SessionLocal()
        try:
            case_a = db.query(Case).filter(Case.case_number == "UT-2026-014").first()
            res = run_rag_pipeline(
                db=db,
                case_id=case_a.id,
                question="What was the hurricane barometric pressure forecast in Miami Florida?",
                use_hybrid=True,
            )
            assert res["abstained"] is True
            assert res["mode"] == "abstained"
            assert res["answer_text"] == settings.ABSTENTION_TEXT
        finally:
            db.close()


def test_citation_verification_logic():
    """Invalid chunk_ids are dropped; uncited documented_fact is downgraded to inference."""
    retrieved_map = {
        "chk_real_1": {
            "chunk_id": "chk_real_1",
            "document_id": "doc_1",
            "document_name": "UT014_Incident_Report.pdf",
            "category": "report",
            "sha256": "abc123",
            "uploaded_at": "2026-03-14T19:50:00",
            "page_number": 1,
            "page_label": "p.1",
            "char_start": 0,
            "char_end": 120,
            "text": "The laptop was stolen from Library Room 204.",
            "semantic_score": 0.72,
            "bm25_score": 0.61,
            "hybrid_score": 0.68,
        }
    }
    raw_stmts = [
        {"text": "Real cited fact.", "type": "documented_fact", "citations": ["chk_real_1", "chk_FAKE_999"]},
        {"text": "Fabricated citation fact.", "type": "documented_fact", "citations": ["chk_HALLUCINATED"]},
    ]
    verified, all_cits, dropped = verify_and_format_statements(raw_stmts, retrieved_map)
    assert dropped == 2
    assert len(verified) == 2
    assert verified[0]["type"] == "documented_fact"
    assert len(verified[0]["citations"]) == 1
    assert verified[0]["citations"][0]["chunk_id"] == "chk_real_1"
    # Second statement had only invalid citation -> MUST downgrade to inference
    assert verified[1]["type"] == "inference"
    assert verified[1]["downgraded_from_fact"] is True
    assert verified[1]["citations"] == []
    assert len(all_cits) == 1


def test_rbac_and_integrity_endpoints():
    with TestClient(app) as client:
        lead_tok = _login(client, "lead@forensicquery.sim", "Lead@123")
        rev_tok = _login(client, "reviewer@forensicquery.sim", "Rev@123")
        inv_tok = _login(client, "investigator@forensicquery.sim", "Inv@123")

        lead_hdr = {"Authorization": f"Bearer {lead_tok}"}
        rev_hdr = {"Authorization": f"Bearer {rev_tok}"}
        inv_hdr = {"Authorization": f"Bearer {inv_tok}"}

        cases = client.get("/api/cases", headers=lead_hdr).json()
        ut_case = next(c for c in cases if c["case_number"] == "UT-2026-014")

        # Reviewer can read documents, cannot ask/upload/delete
        docs = client.get(f"/api/cases/{ut_case['id']}/documents", headers=rev_hdr)
        assert docs.status_code == 200
        assert len(docs.json()) == 8

        ask_rev = client.post(
            f"/api/cases/{ut_case['id']}/ask",
            headers=rev_hdr,
            json={"question": "What laptop was stolen?"},
        )
        assert ask_rev.status_code == 403

        # Investigator cannot access Audit Log (Admin/Lead only)
        assert client.get("/api/audit", headers=inv_hdr).status_code == 403
        assert client.get("/api/audit", headers=lead_hdr).status_code == 200

        # SHA-256 verify integrity returns match=True
        first_doc = docs.json()[0]
        ver = client.get(
            f"/api/cases/{ut_case['id']}/documents/{first_doc['id']}/verify-integrity",
            headers=lead_hdr,
        )
        assert ver.status_code == 200
        assert ver.json()["match"] is True
