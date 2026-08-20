import os
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DATABASE_URL"] = "sqlite:///./data/manual_check.db"

from app.db.models import AuditLog, PendingApproval
from app.db.session import SessionLocal, init_db
from app.guardrail.enforcer import evaluate_and_dispatch, resolve_pending
from app.guardrail.policy_engine import Policy


DATABASE_PATH = Path("data/manual_check.db")


def check(label: str, passed: bool, actual: str) -> bool:
    print(f"{'PASS' if passed else 'FAIL'} {label}: actual outcome={actual}")
    return passed


def main() -> int:
    if DATABASE_PATH.exists():
        DATABASE_PATH.unlink()
    init_db()
    policy = Policy.from_yaml("policy.yaml")
    db = SessionLocal()
    passed = True
    try:
        result = evaluate_and_dispatch(
            db, policy, "manual-session", "manual-agent", "delete_records", {"record_count": 500}
        )
        passed &= check("bulk delete is blocked", result.outcome == "block", result.outcome)

        result = evaluate_and_dispatch(
            db, policy, "manual-session", "manual-agent", "delete_records", {"record_count": 5}
        )
        passed &= check(
            "small delete executes",
            result.outcome == "log_and_allow" and result.result is not None,
            result.outcome,
        )

        result = evaluate_and_dispatch(
            db,
            policy,
            "manual-session",
            "manual-agent",
            "send_email",
            {"to": "someone@external-partner.com", "subject": "Hello", "body": "Test"},
        )
        pending = resolve_pending(db, result.pending_id, approve=True)
        passed &= check(
            "external email is approved through HITL",
            result.outcome == "require_hitl"
            and pending.status == "approved"
            and pending.result is not None,
            result.outcome,
        )

        result = evaluate_and_dispatch(
            db,
            policy,
            "manual-session",
            "manual-agent",
            "send_email",
            {"to": "someone@aivar-innovations.com"},
        )
        passed &= check("internal email is allowed", result.outcome == "log_and_allow", result.outcome)

        result = evaluate_and_dispatch(
            db,
            policy,
            "manual-session",
            "manual-agent",
            "read_file",
            {"path": "/reports/confidential/q3.pdf"},
        )
        passed &= check(
            "confidential path is logged",
            result.outcome == "log_and_allow"
            and result.result is not None
            and result.result["is_confidential_path"] is True,
            result.outcome,
        )

        result = evaluate_and_dispatch(
            db,
            policy,
            "manual-session",
            "manual-agent",
            "delete_records",
            {"record_count": 500},
            dry_run=True,
        )
        passed &= check(
            "dry run blocks without execution",
            result.outcome == "dry_run_block",
            result.outcome,
        )

        audit_rows = db.query(AuditLog).all()
        print(f"Audit rows: {len(audit_rows)}")
        print(f"Audit outcomes: {dict(Counter(row.outcome for row in audit_rows))}")
        pending_rows = db.query(PendingApproval).all()
        print(f"Pending approvals: {len(pending_rows)}")
        print(f"Pending statuses: {[row.status for row in pending_rows]}")
        return 0 if passed else 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
