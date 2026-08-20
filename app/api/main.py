import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import desc, func, select, text
from sqlalchemy.orm import Session

from app.agent.agent_loop import run_agent_task
from app.agent.llm_client import LLMProviderError
from app.api.logging_config import configure_logging
from app.api.middleware import RequestContextMiddleware
from app.api.schemas import (
    AgentRunRequest,
    AgentRunResponse,
    ApprovalActionRequest,
    AuditListResponse,
    AuditLogOut,
    AuditStatsResponse,
    HealthResponse,
    PendingApprovalOut,
    PolicyResponse,
    PolicyRuleOut,
)
from app.config import get_settings
from app.db.models import AuditLog, PendingApproval
from app.db.session import SessionLocal, get_db, init_db
from app.guardrail.enforcer import resolve_pending
from app.guardrail.policy_engine import Policy


logger = logging.getLogger("action_guardrail.api")
templates = Jinja2Templates(directory="app/api/templates")
settings = get_settings()


@asynccontextmanager
async def lifespan(application: FastAPI):
    configure_logging(settings)
    init_db()
    application.state.policy = Policy.from_yaml(settings.policy_path)
    logger.info(
        "application_started",
        extra={"llm_provider": settings.resolved_llm_provider()},
    )
    yield


app = FastAPI(title="Action Guardrail", version="0.1.0", lifespan=lifespan)
app.add_middleware(RequestContextMiddleware)


@app.exception_handler(ValueError)
async def value_error_handler(_: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"error": "bad_request", "detail": str(exc)})


@app.exception_handler(LLMProviderError)
async def llm_provider_error_handler(_: Request, exc: LLMProviderError) -> JSONResponse:
    return JSONResponse(
        status_code=502,
        content={"error": "llm_provider_error", "detail": str(exc)},
    )


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    database = "ok"
    status = "ok"
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("health_database_check_failed")
        database = "error"
        status = "degraded"
    return HealthResponse(
        status=status,
        service=settings.service_name,
        environment=settings.environment,
        database=database,
        llm_provider=settings.resolved_llm_provider(),
    )


@app.post("/agent/run", response_model=AgentRunResponse)
def agent_run(body: AgentRunRequest, request: Request, db: Session = Depends(get_db)) -> AgentRunResponse:
    result = run_agent_task(
        db,
        request.app.state.policy,
        body.agent_id,
        body.task,
        dry_run=body.dry_run,
    )
    return AgentRunResponse(**result)


@app.get("/audit", response_model=AuditListResponse)
def audit(
    outcome: str | None = None,
    agent_id: str | None = None,
    session_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
) -> AuditListResponse:
    if limit < 1 or limit > 200:
        raise ValueError("limit must be between 1 and 200")
    if offset < 0:
        raise ValueError("offset must be non-negative")
    filters = []
    if outcome is not None:
        filters.append(AuditLog.outcome == outcome)
    if agent_id is not None:
        filters.append(AuditLog.agent_id == agent_id)
    if session_id is not None:
        filters.append(AuditLog.session_id == session_id)
    total = db.scalar(select(func.count()).select_from(AuditLog).where(*filters)) or 0
    rows = db.scalars(
        select(AuditLog)
        .where(*filters)
        .order_by(desc(AuditLog.timestamp))
        .offset(offset)
        .limit(limit)
    ).all()
    return AuditListResponse(items=[AuditLogOut.model_validate(row) for row in rows], total=total)


@app.get("/audit/stats", response_model=AuditStatsResponse)
def audit_stats(db: Session = Depends(get_db)) -> AuditStatsResponse:
    rows = db.execute(
        select(AuditLog.outcome, func.count()).group_by(AuditLog.outcome)
    ).all()
    counts = {outcome: count for outcome, count in rows}
    return AuditStatsResponse(counts=counts, total=sum(counts.values()))


@app.get("/pending", response_model=list[PendingApprovalOut])
def pending(
    status: str = "pending",
    db: Session = Depends(get_db),
) -> list[PendingApprovalOut]:
    rows = db.scalars(
        select(PendingApproval)
        .where(PendingApproval.status == status)
        .order_by(PendingApproval.created_at.asc())
    ).all()
    return [PendingApprovalOut.model_validate(row) for row in rows]


@app.post("/pending/{pending_id}/approve", response_model=PendingApprovalOut)
def approve_pending(
    pending_id: str,
    body: ApprovalActionRequest,
    db: Session = Depends(get_db),
) -> PendingApprovalOut:
    row = resolve_pending(db, pending_id, approve=True, note=body.note)
    return PendingApprovalOut.model_validate(row)


@app.post("/pending/{pending_id}/reject", response_model=PendingApprovalOut)
def reject_pending(
    pending_id: str,
    body: ApprovalActionRequest,
    db: Session = Depends(get_db),
) -> PendingApprovalOut:
    row = resolve_pending(db, pending_id, approve=False, note=body.note)
    return PendingApprovalOut.model_validate(row)


@app.get("/policy", response_model=PolicyResponse)
def policy(request: Request) -> PolicyResponse:
    loaded_policy: Policy = request.app.state.policy
    return PolicyResponse(
        rules=[PolicyRuleOut.model_validate(rule, from_attributes=True) for rule in loaded_policy.rules],
        default_action=loaded_policy.default_action,
    )


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request=request, name="dashboard.html")
