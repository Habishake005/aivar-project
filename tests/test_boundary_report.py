from app.guardrail.policy_engine import Policy


def test_boundary_report(capsys):
    decision = Policy.from_yaml("policy.yaml").evaluate("delete_records", {"record_count": 100})
    print(f"record_count=100 outcome={decision.outcome} matched_rule={decision.matched_rule}")
    assert decision.outcome == "log_and_allow"
    assert decision.matched_rule is None
