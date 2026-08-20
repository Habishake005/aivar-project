from uuid import uuid4

from sqlalchemy.orm import Session

from app.agent.llm_client import decide_tool_call
from app.guardrail.enforcer import evaluate_and_dispatch
from app.guardrail.policy_engine import Policy


def run_agent_task(
    db: Session,
    policy: Policy,
    agent_id: str,
    task: str,
    dry_run: bool = False,
) -> dict:
    session_id = str(uuid4())
    decision = decide_tool_call(task)
    tool = decision["tool"]
    if tool is None:
        return {
            "session_id": session_id,
            "task": task,
            "tool": None,
            "message": "no applicable tool call was identified for this task",
        }

    enforcement = evaluate_and_dispatch(
        db,
        policy,
        session_id,
        agent_id,
        tool,
        decision["params"],
        dry_run=dry_run,
    )
    return {
        "session_id": session_id,
        "task": task,
        "tool": tool,
        "params": decision["params"],
        "provider": decision["provider"],
        "outcome": enforcement.outcome,
        "matched_rule": enforcement.matched_rule,
        "reason": enforcement.reason,
        "result": enforcement.result,
        "pending_id": enforcement.pending_id,
        "dry_run": enforcement.dry_run,
    }
