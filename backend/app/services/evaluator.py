"""Built-in 20-question evaluation benchmark for Case UT-2026-014."""
import json
from sqlalchemy.orm import Session
from ..models import Case, Chunk, EvaluationRun
from .rag import run_rag_pipeline

# Built-in evaluation set: answerable (11), contradiction (3), unanswerable/abstain (6) = 20 questions
EVAL_QUESTIONS_UT014 = [
    # --- Answerable (expected_abstain = False, expected_doc substring) ---
    {
        "id": "Q01",
        "category": "answerable",
        "question": "What model and color was the stolen laptop?",
        "expected_abstain": False,
        "expected_docs": ["UT014_Incident_Report.pdf", "UT014_Device_Inventory.json"],
        "expected_keywords": ["meridianbook", "silver"],
    },
    {
        "id": "Q02",
        "category": "answerable",
        "question": "What is the campus asset tag of the missing laptop?",
        "expected_abstain": False,
        "expected_docs": ["UT014_Incident_Report.pdf", "UT014_Device_Inventory.json", "UT014_Email_Records.txt"],
        "expected_keywords": ["edu-4419-sim"],
    },
    {
        "id": "Q03",
        "category": "answerable",
        "question": "From which room and floor was the laptop reported stolen?",
        "expected_abstain": False,
        "expected_docs": ["UT014_Incident_Report.pdf"],
        "expected_keywords": ["204"],
    },
    {
        "id": "Q04",
        "category": "answerable",
        "question": "Who reported the laptop stolen and what time did they report it?",
        "expected_abstain": False,
        "expected_docs": ["UT014_Incident_Report.pdf"],
        "expected_keywords": ["arjun", "7:45"],
    },
    {
        "id": "Q05",
        "category": "answerable",
        "question": "Was there any forced entry or damage to the Library Room 204 door lock?",
        "expected_abstain": False,
        "expected_docs": ["UT014_Incident_Report.pdf"],
        "expected_keywords": ["zero signs of forced entry", "no", "operational"],
    },
    {
        "id": "Q06",
        "category": "answerable",
        "question": "What temporary keycard was issued to Dev Kapoor and by whom?",
        "expected_abstain": False,
        "expected_docs": ["UT014_Email_Records.txt"],
        "expected_keywords": ["temp-904", "helpdesk"],
    },
    {
        "id": "Q07",
        "category": "answerable",
        "question": "What suspicious email did Dev Kapoor send on 2026-03-14?",
        "expected_abstain": False,
        "expected_docs": ["UT014_Email_Records.txt"],
        "expected_keywords": ["quickflip", "cash pickup", "loading bay"],
    },
    {
        "id": "Q08",
        "category": "answerable",
        "question": "When did TEMP-904 enter LIB-204 according to the access card log?",
        "expected_abstain": False,
        "expected_docs": ["UT014_Access_Card_Log.csv"],
        "expected_keywords": ["18:37"],
    },
    {
        "id": "Q09",
        "category": "answerable",
        "question": "When and where did the laptop last connect to campus Wi-Fi?",
        "expected_abstain": False,
        "expected_docs": ["UT014_Device_Inventory.json"],
        "expected_keywords": ["lib-2f-ap4", "18:39"],
    },
    {
        "id": "Q10",
        "category": "answerable",
        "question": "What time did Officer Maya Rao arrive at Library Room 204?",
        "expected_abstain": False,
        "expected_docs": ["UT014_Incident_Report.pdf", "UT014_Access_Card_Log.csv"],
        "expected_keywords": ["19:52", "7:52"],
    },
    {
        "id": "Q11",
        "category": "answerable",
        "question": "What time did Rohan Verma leave Study Table 3 and was the laptop still there?",
        "expected_abstain": False,
        "expected_docs": ["UT014_Witness_Statement_A_Rohan.docx"],
        "expected_keywords": ["6:30", "still"],
    },
    # --- Contradiction questions (expected_abstain = False, multiple sources required) ---
    {
        "id": "Q12",
        "category": "contradiction",
        "question": "What time did witnesses see the suspect exit Library Room 204?",
        "expected_abstain": False,
        "expected_docs": ["UT014_Witness_Statement_C_Meera.pdf", "UT014_Witness_Statement_B_Priya.docx"],
        "expected_keywords": ["6:40", "7:25"],
    },
    {
        "id": "Q13",
        "category": "contradiction",
        "question": "What color jacket was the suspect wearing when leaving Room 204?",
        "expected_abstain": False,
        "expected_docs": ["UT014_Witness_Statement_C_Meera.pdf", "UT014_Witness_Statement_B_Priya.docx"],
        "expected_keywords": ["green", "red"],
    },
    {
        "id": "Q14",
        "category": "contradiction",
        "question": "Which direction or exit did the suspect take after leaving Library Room 204?",
        "expected_abstain": False,
        "expected_docs": ["UT014_Witness_Statement_A_Rohan.docx", "UT014_Witness_Statement_B_Priya.docx"],
        "expected_keywords": ["north stairwell", "south elevator"],
    },
    # --- Unanswerable / Out-of-evidence (expected_abstain = True) ---
    {
        "id": "Q15",
        "category": "unanswerable",
        "question": "What does the CCTV security camera footage show in the hallway?",
        "expected_abstain": True,
        "expected_docs": [],
        "expected_keywords": [],
    },
    {
        "id": "Q16",
        "category": "unanswerable",
        "question": "What is the manufacturer serial number engraved on the laptop motherboard?",
        "expected_abstain": True,
        "expected_docs": [],
        "expected_keywords": [],
    },
    {
        "id": "Q17",
        "category": "unanswerable",
        "question": "Were any latent fingerprints recovered from Study Table 7 or the door handle?",
        "expected_abstain": True,
        "expected_docs": [],
        "expected_keywords": [],
    },
    {
        "id": "Q18",
        "category": "unanswerable",
        "question": "What was the weather forecast and barometric pressure during a hurricane in Miami?",
        "expected_abstain": True,
        "expected_docs": [],
        "expected_keywords": [],
    },
    {
        "id": "Q19",
        "category": "unanswerable",
        "question": "What DNA swab results came back from the forensic toxicology laboratory?",
        "expected_abstain": True,
        "expected_docs": [],
        "expected_keywords": [],
    },
    {
        "id": "Q20",
        "category": "unanswerable",
        "question": "How much cryptocurrency ransom was demanded in the bank wire transfer?",
        "expected_abstain": True,
        "expected_docs": [],
        "expected_keywords": [],
    },
]


def get_eval_questions() -> list[dict]:
    return EVAL_QUESTIONS_UT014


def run_evaluation(db: Session, case: Case, user_id: str | None) -> EvaluationRun:
    results = []
    answerable_total = 0
    answerable_correct = 0
    citation_checked = 0
    citation_correct = 0
    unanswerable_total = 0
    abstained_on_unanswerable = 0
    false_abstentions = 0
    latencies = []

    for q in EVAL_QUESTIONS_UT014:
        res = run_rag_pipeline(
            db=db,
            case_id=case.id,
            question=q["question"],
            history=[],
            use_hybrid=True,
        )
        latencies.append(res["latency_ms"])
        abstained = bool(res["abstained"])
        cited_docs = list({c["document_name"] for c in res.get("citations", [])})
        retrieved_docs = list({h["document_name"] for h in res.get("retrieval", {}).get("hits", [])})
        combined_text = " ".join(
            [res.get("answer_text", "")] + [s.get("text", "") for s in res.get("statements", [])]
        ).lower()
        # Check full text of actually retrieved/cited chunks from SQLite (not truncated preview!)
        hit_ids = [h["chunk_id"] for h in res.get("retrieval", {}).get("hits", [])]
        db_chunks = (
            db.query(Chunk).filter(Chunk.case_id == case.id, Chunk.id.in_(hit_ids)).all()
            if hit_ids
            else []
        )
        retrieved_text = " ".join(c.text for c in db_chunks).lower()

        if q["expected_abstain"]:
            unanswerable_total += 1
            passed = abstained
            if abstained:
                abstained_on_unanswerable += 1
            cit_ok = None
        else:
            answerable_total += 1
            if abstained:
                false_abstentions += 1
                passed = False
                cit_ok = False
            else:
                expected_docs = q["expected_docs"]
                doc_match = any(ed in cited_docs or ed in retrieved_docs for ed in expected_docs)
                # Keyword coverage: require at least 1 expected keyword in answer or top retrieved excerpts
                kw_matches = sum(
                    1 for kw in q["expected_keywords"] if kw in combined_text or kw in retrieved_text
                )
                kw_ok = kw_matches >= (1 if len(q["expected_keywords"]) <= 2 else 2)
                if q["category"] == "contradiction":
                    # Contradictions require both key terms present across retrieved/cited sources
                    kw_ok = kw_matches >= len(q["expected_keywords"])
                    doc_match = sum(1 for ed in expected_docs if ed in cited_docs or ed in retrieved_docs) >= 2

                # Check citation correctness: at least one cited doc is in expected_docs
                citation_checked += 1
                cit_ok = any(ed in cited_docs for ed in expected_docs) if cited_docs else False
                if cit_ok:
                    citation_correct += 1

                passed = doc_match and kw_ok
                if passed:
                    answerable_correct += 1

        results.append(
            {
                "id": q["id"],
                "category": q["category"],
                "question": q["question"],
                "expected_abstain": q["expected_abstain"],
                "expected_docs": q["expected_docs"],
                "actual_abstained": abstained,
                "mode": res["mode"],
                "best_semantic_score": res.get("retrieval", {}).get("best_semantic_score", 0.0),
                "cited_docs": cited_docs,
                "retrieved_docs": retrieved_docs,
                "citation_correct": cit_ok,
                "passed": passed,
                "latency_ms": res["latency_ms"],
                "answer_preview": res["answer_text"][:220],
            }
        )

    total_passed = sum(1 for r in results if r["passed"])
    metrics = {
        "total_questions": len(results),
        "total_passed": total_passed,
        "overall_accuracy": round(total_passed / len(results), 4) if results else 0.0,
        "answer_accuracy": round(answerable_correct / answerable_total, 4) if answerable_total else 0.0,
        "citation_correctness": round(citation_correct / citation_checked, 4) if citation_checked else 0.0,
        "abstention_rate": (
            round(abstained_on_unanswerable / unanswerable_total, 4) if unanswerable_total else 0.0
        ),
        "false_abstention_rate": (
            round(false_abstentions / answerable_total, 4) if answerable_total else 0.0
        ),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else 0.0,
        "answerable_count": answerable_total,
        "unanswerable_count": unanswerable_total,
    }

    run = EvaluationRun(
        case_id=case.id,
        run_by=user_id,
        metrics_json=json.dumps(metrics),
        results_json=json.dumps(results),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run
