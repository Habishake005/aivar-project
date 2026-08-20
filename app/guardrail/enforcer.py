import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import AuditLog, PendingApproval
from app.guardrail.policy_engine import Policy
from app.tools.mock_tools import execute_tool


logger = logging.getLogger("guardrail.enforcer")


@dataclass
class EnforcementResult:
    outcome: str
    matched_rule: str | None
    reason: str | None
    result: dict[str, Any] | None
    pending_id: str | None
    dry_run: bool


def _audit(
    db: Session,
    session_id: str,
    agent_id: str,
    tool: str,
    params: dict[str, Any],
    outcome: str,
    matched_rule: str | None,
    reason: str | None,
    result: dict[str, Any] | None,
) -> None:
    db.add(
        AuditLog(
            session_id=session_id,
            agent_id=agent_id,
            tool=tool,
            params=params,
            outcome=outcome,
            matched_rule=matched_rule,
            reason=reason,
            result=result,
        )
    )
    db.commit()


def evaluate_and_dispatch(
    db: Session,
    policy: Policy,
    session_id: str,
    agent_id: str,
    tool: str,
    params: dict,
    dry_run: bool = False,
) -> EnforcementResult:
    decision = policy.evaluate(tool, params)
    logger.info(
        "tool=%s agent_id=%s matched_rule=%s outcome=%s dry_run=%s",
        tool,
        agent_id,
        decision.matched_rule,
        decision.outcome,
        dry_run,
    )

    if dry_run:
        outcome = f"dry_run_{decision.outcome}"
        _audit(
            db,
            session_id,
            agent_id,
            tool,
            params,
            outcome,
            decision.matched_rule,
            decision.reason,
            None,
        )
        return EnforcementResult(
            outcome=outcome,
            matched_rule=decision.matched_rule,
            reason=decision.reason,
            result=None,
            pending_id=None,
            dry_run=True,
        )

    if decision.outcome == "block":
        _audit(
            db,
            session_id,
            agent_id,
            tool,
            params,
            "block",
            decision.matched_rule,
            decision.reason,
            None,
        )
        return EnforcementResult(
            outcome="block",
            matched_rule=decision.matched_rule,
            reason=decision.reason,
            result=None,
            pending_id=None,
            dry_run=False,
        )

    if decision.outcome == "require_hitl":
        pending = PendingApproval(
            session_id=session_id,
            agent_id=agent_id,
            tool=tool,
            params=params,
            matched_rule=decision.matched_rule,
            reason=decision.reason,
            status="pending",
        )
        db.add(pending)
        db.commit()
        db.refresh(pending)
        _audit(
            db,
            session_id,
            agent_id,
            tool,
            params,
            "require_hitl",
            decision.matched_rule,
            decision.reason,
            None,
        )
        return EnforcementResult(
            outcome="require_hitl",
            matched_rule=decision.matched_rule,
            reason=decision.reason,
            result=None,
            pending_id=pending.id,
            dry_run=False,
        )

    try:
        result = execute_tool(tool, params)
        outcome = "log_and_allow"
    except Exception as error:
        result = {"error": str(error)}
        outcome = "error"
    _audit(
        db,
        session_id,
        agent_id,
        tool,
        params,
        outcome,
        decision.matched_rule,
        decision.reason,
        result,
    )
    return EnforcementResult(
        outcome=outcome,
        matched_rule=decision.matched_rule,
        reason=decision.reason,
        result=result,
        pending_id=None,
        dry_run=False,
    )


def resolve_pending(
    db: Session, pending_id: str, approve: bool, note: str = ""
) -> PendingApproval:
    pending = db.get(PendingApproval, pending_id)
    if pending is None:
        raise ValueError(f"Pending approval not found: {pending_id}")
    if pending.resolved_at is not None or pending.status != "pending":
        raise ValueError(f"Pending approval already resolved: {pending_id}")

    pending.resolved_at = datetime.now(timezone.utc)
    pending.resolver_note = note
    result = None
    if approve:
        pending.status = "approved"
        try:
            result = execute_tool(pending.tool, pending.params)
        except Exception as error:
            result = {"error": str(error)}
        pending.result = result
        resolution_outcome = "require_hitl_approved"
    else:
        pending.status = "rejected"
        pending.result = None
        resolution_outcome = "require_hitl_rejected"

    db.add(pending)
    db.commit()
    db.refresh(pending)
    _audit(
        db,
        pending.session_id,
        pending.agent_id,
        pending.tool,
        pending.params,
        resolution_outcome,
        pending.matched_rule,
        pending.reason,
        result,
    )
    return pending
