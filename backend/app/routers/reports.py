"""Report generation & PDF/DOCX download routes."""
import json
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..auth import get_accessible_case, get_current_user
from ..database import get_db
from ..models import Report, User
from ..services.audit import log_audit
from ..services.reports import generate_case_report

router = APIRouter(prefix="/api/cases/{case_id}/reports", tags=["reports"])


def _report_out(r: Report) -> dict:
    summary = json.loads(r.summary_json or "{}")
    return {
        "id": r.id,
        "case_id": r.case_id,
        "title": r.title,
        "generation_mode": summary.get("generation_mode", "unknown"),
        "stats": summary.get("stats", {}),
        "has_pdf": bool(r.pdf_path and Path(r.pdf_path).is_file()),
        "has_docx": bool(r.docx_path and Path(r.docx_path).is_file()),
        "created_at": r.created_at.isoformat(),
    }


@router.get("")
def list_reports(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_accessible_case(case_id, user, db)
    reps = (
        db.query(Report)
        .filter(Report.case_id == case_id)
        .order_by(Report.created_at.desc())
        .all()
    )
    return [_report_out(r) for r in reps]


@router.post("/generate")
def generate_report(
    case_id: str,
    title: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = get_accessible_case(case_id, user, db, require_write=True)
    report = generate_case_report(db, case, user.id, title=title)
    log_audit(
        db,
        action="report_generate",
        details=f"Generated PDF & DOCX report '{report.title}'",
        user=user,
        case_id=case.id,
    )
    return _report_out(report)


@router.get("/{report_id}/download/{fmt}")
def download_report(
    case_id: str,
    report_id: str,
    fmt: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_accessible_case(case_id, user, db)
    report = db.query(Report).filter(Report.id == report_id, Report.case_id == case_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found.")
    fmt_low = fmt.lower()
    if fmt_low == "pdf" and report.pdf_path and Path(report.pdf_path).is_file():
        return FileResponse(
            path=report.pdf_path,
            media_type="application/pdf",
            filename=f"{report.title.replace(' ', '_')}.pdf",
        )
    if fmt_low == "docx" and report.docx_path and Path(report.docx_path).is_file():
        return FileResponse(
            path=report.docx_path,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename=f"{report.title.replace(' ', '_')}.docx",
        )
    raise HTTPException(status_code=404, detail=f"Report format '{fmt}' not available.")


@router.delete("/{report_id}")
def delete_report(
    case_id: str,
    report_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_accessible_case(case_id, user, db, require_write=True)
    report = db.query(Report).filter(Report.id == report_id, Report.case_id == case_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found.")
    for p in (report.pdf_path, report.docx_path):
        if p:
            try:
                Path(p).unlink(missing_ok=True)
            except Exception:
                pass
    db.delete(report)
    db.commit()
    log_audit(db, action="report_delete", details=f"Deleted report '{report.title}'", user=user, case_id=case_id)
    return {"message": "Report deleted."}
