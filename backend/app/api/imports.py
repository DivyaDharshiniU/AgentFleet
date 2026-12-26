"""POST /api/imports: the only way data enters the system."""
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.db.loader import replace_register
from app.db.session import get_db
from app.engine.parsing import ImportDataError
from app.engine.pipeline import run_pipeline
from app.settings import get_settings

router = APIRouter(prefix="/api", tags=["imports"])

MAX_FILE_BYTES = 10 * 1024 * 1024


async def _read(kind: str, upload: Optional[UploadFile]) -> bytes:
    if upload is None:
        raise HTTPException(400, f"missing file: {kind}")
    content = await upload.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(413, f"{kind} is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB")
    return content


@router.post("/imports")
async def create_import(
    agents: Optional[UploadFile] = File(None, description="agents.csv"),
    employees: Optional[UploadFile] = File(None, description="employees.csv"),
    connectors: Optional[UploadFile] = File(None, description="connectors.csv"),
    exemptions: Optional[UploadFile] = File(None, description="exemptions.csv"),
    db: Session = Depends(get_db),
):
    """Parse and clean the four files in memory, then replace the register in one transaction.
    Reviewer decisions are kept."""
    uploads = {"agents": agents, "employees": employees, "connectors": connectors, "exemptions": exemptions}
    missing = [k for k, v in uploads.items() if v is None]
    if missing:
        raise HTTPException(400, f"missing file(s): {', '.join(missing)}")
    files = {kind: await _read(kind, upload) for kind, upload in uploads.items()}

    settings = get_settings()
    try:
        result = run_pipeline(
            files, as_of=settings.as_of_date, credit_price_usd=settings.credit_price_usd,
            governance_mailbox=settings.governance_mailbox,
        )
    except ImportDataError as exc:
        raise HTTPException(400, str(exc)) from exc

    with db.begin():  # one transaction: commits on success, rolls back on any error
        run = replace_register(db, result, settings.as_of_date)

    return {
        "import_run_id": run.id,
        "as_of_date": settings.as_of_date.isoformat(),
        "rows_in_file": result.stats["rows_in_file"],
        "duplicate_rows_removed": result.stats["duplicate_rows_removed"],
        "agents_in_register": result.stats["agents_in_register"],
        "employees_loaded": len(result.employees),
        "connectors_loaded": len(result.connectors),
        "exemption_rows": len(result.exemptions),
        "valid_exemptions": result.stats["valid_exemptions"],
        "exemption_issue_counts": {
            "EXEMPTION_UNKNOWN_AGENT": result.stats["exemption_unknown_agent"],
            "EXEMPTION_EXPIRED": result.stats["exemption_expired"],
        },
        "issue_counts": result.stats["issue_counts"],
    }

