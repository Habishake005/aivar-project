from pathlib import Path

import pytest

from app.guardrail.policy_engine import Policy


@pytest.fixture
def policy():
    return Policy.from_yaml("policy.yaml")


def test_real_policy_has_three_ordered_rules(policy):
    assert [rule.id for rule in policy.rules] == [
        "bulk-delete-block",
        "external-email-hitl",
        "confidential-path-log",
    ]
    assert policy.default_action == "log_and_allow"


def test_delete_threshold_and_boundary(policy):
    assert policy.evaluate("delete_records", {"record_count": 101}).outcome == "block"
    boundary = policy.evaluate("delete_records", {"record_count": 100})
    assert boundary.outcome != "block"
    assert boundary.matched_rule is None
    assert policy.evaluate("delete_records", {"record_count": 5}).outcome == "log_and_allow"


def test_email_domain_policy(policy):
    external = policy.evaluate("send_email", {"to": "person@external.example"})
    internal = policy.evaluate("send_email", {"to": "person@aivar-innovations.com"})
    assert external.outcome == "require_hitl"
    assert external.matched_rule == "external-email-hitl"
    assert internal.outcome == "log_and_allow"
    assert internal.matched_rule is None


def test_confidential_path_policy(policy):
    confidential = policy.evaluate("read_file", {"path": "/Reports/ConFiDeNtIaL/q3.pdf"})
    ordinary = policy.evaluate("read_file", {"path": "/reports/public/q3.pdf"})
    assert confidential.outcome == "log_and_allow"
    assert confidential.matched_rule == "confidential-path-log"
    assert ordinary.outcome == "log_and_allow"
    assert ordinary.matched_rule is None


def test_invalid_action_raises_value_error(tmp_path: Path):
    invalid_policy = tmp_path / "invalid.yaml"
    invalid_policy.write_text(
        "rules:\n  - id: bad\n    tool: delete_records\n    action: explode\n    reason: bad\ndefault_action: log_and_allow\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Invalid action"):
        Policy.from_yaml(str(invalid_policy))
