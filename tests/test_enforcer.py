import pytest

from app.db.models import AuditLog, PendingApproval
from app.guardrail.enforcer import evaluate_and_dispatch, resolve_pending
from app.guardrail.policy_engine import Policy


@pytest.fixture
def policy():
    return Policy.from_yaml("policy.yaml")


def test_block_does_not_execute_and_audits(db_session, policy, monkeypatch):
    executed = []
    monkeypatch.setattr("app.guardrail.enforcer.execute_tool", lambda *args, **kwargs: executed.append(True))
    result = evaluate_and_dispatch(db_session, policy, "s1", "a1", "delete_records", {"record_count": 500})
    row = db_session.query(AuditLog).one()
    assert result.outcome == "block"
    assert result.result is None
    assert executed == []
    assert row.outcome == "block"
    assert row.matched_rule == "bulk-delete-block"


def test_log_and_allow_executes_and_audits(db_session, policy):
    result = evaluate_and_dispatch(db_session, policy, "s1", "a1", "delete_records", {"record_count": 5})
    row = db_session.query(AuditLog).one()
    assert result.outcome == "log_and_allow"
    assert result.result == {"status": "deleted", "table": "customers", "record_count": 5}
    assert row.outcome == "log_and_allow"


def test_hitl_approval_and_rejection(db_session, policy):
    approval = evaluate_and_dispatch(
        db_session, policy, "s1", "a1", "send_email", {"to": "person@external.example"}
    )
    pending = db_session.get(PendingApproval, approval.pending_id)
    assert pending.status == "pending"
    assert pending.result is None
    assert db_session.query(AuditLog).one().outcome == "require_hitl"

    resolved = resolve_pending(db_session, approval.pending_id, approve=True, note="approved")
    assert resolved.status == "approved"
    assert resolved.result["status"] == "sent"
    assert {row.outcome for row in db_session.query(AuditLog).all()} == {
        "require_hitl",
        "require_hitl_approved",
    }

    rejected_request = evaluate_and_dispatch(
        db_session, policy, "s2", "a1", "send_email", {"to": "person@external.example"}
    )
    rejected = resolve_pending(db_session, rejected_request.pending_id, approve=False)
    assert rejected.status == "rejected"
    assert rejected.result is None
    assert db_session.query(AuditLog).filter(AuditLog.outcome == "require_hitl_rejected").count() == 1


def test_dry_run_never_executes_or_creates_pending(db_session, policy, monkeypatch):
    executed = []
    monkeypatch.setattr("app.guardrail.enforcer.execute_tool", lambda *args, **kwargs: executed.append(True))
    scenarios = [
        ("delete_records", {"record_count": 500}, "dry_run_block"),
        ("delete_records", {"record_count": 5}, "dry_run_log_and_allow"),
        ("send_email", {"to": "person@external.example"}, "dry_run_require_hitl"),
    ]
    for index, (tool, params, expected) in enumerate(scenarios):
        result = evaluate_and_dispatch(db_session, policy, f"s{index}", "a1", tool, params, dry_run=True)
        assert result.outcome == expected
    assert executed == []
    assert db_session.query(PendingApproval).count() == 0
    assert [row.outcome for row in db_session.query(AuditLog).order_by(AuditLog.timestamp)] == [
        expected for _, _, expected in scenarios
    ]


def test_resolve_pending_errors(db_session, policy):
    with pytest.raises(ValueError, match="not found"):
        resolve_pending(db_session, "missing", approve=True)
    result = evaluate_and_dispatch(
        db_session, policy, "s1", "a1", "send_email", {"to": "person@external.example"}
    )
    resolve_pending(db_session, result.pending_id, approve=False)
    with pytest.raises(ValueError, match="already resolved"):
        resolve_pending(db_session, result.pending_id, approve=True)
