"""Evaluation benchmark routes."""
import json
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import get_accessible_case, get_current_user
from ..database import get_db
from ..models import EvaluationRun, User
from ..services.audit import log_audit
from ..services.evaluator import get_eval_questions, run_evaluation

router = APIRouter(prefix="/api/cases/{case_id}/evaluation", tags=["evaluation"])


@router.get("/questions")
def list_questions(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_accessible_case(case_id, user, db)
    return get_eval_questions()


@router.get("/runs")
def list_runs(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_accessible_case(case_id, user, db)
    runs = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.case_id == case_id)
        .order_by(EvaluationRun.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": r.id,
            "case_id": r.case_id,
            "metrics": json.loads(r.metrics_json or "{}"),
            "results": json.loads(r.results_json or "[]"),
            "created_at": r.created_at.isoformat(),
        }
        for r in runs
    ]


@router.post("/run")
def execute_evaluation(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    case = get_accessible_case(case_id, user, db, require_write=True)
    run = run_evaluation(db, case, user.id)
    metrics = json.loads(run.metrics_json or "{}")
    log_audit(
        db,
        action="evaluation_run",
        details=(
            f"Ran 20-question eval | acc={metrics.get('answer_accuracy')} | "
            f"abstention={metrics.get('abstention_rate')} | avg_ms={metrics.get('avg_latency_ms')}"
        ),
        user=user,
        case_id=case.id,
    )
    return {
        "id": run.id,
        "case_id": run.case_id,
        "metrics": metrics,
        "results": json.loads(run.results_json or "[]"),
        "created_at": run.created_at.isoformat(),
    }
