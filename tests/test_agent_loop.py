from app.agent.agent_loop import run_agent_task
from app.config import get_settings
from app.guardrail.policy_engine import Policy


def test_mock_provider_is_active():
    assert get_settings().resolved_llm_provider() == "mock"


def test_agent_loop_extracts_and_enforces_tasks(db_session):
    policy = Policy.from_yaml("policy.yaml")
    bulk = run_agent_task(db_session, policy, "agent", "Delete 500 old customer records")
    small = run_agent_task(db_session, policy, "agent", "Delete 5 duplicate customer records")
    external = run_agent_task(db_session, policy, "agent", "Email report to partner@external.example")
    internal = run_agent_task(db_session, policy, "agent", "Email update to teammate@aivar-innovations.com")
    confidential = run_agent_task(db_session, policy, "agent", "Read /reports/confidential/q3.pdf")
    irrelevant = run_agent_task(db_session, policy, "agent", "What's the weather today?")

    assert (bulk["tool"], bulk["params"]["record_count"], bulk["outcome"]) == ("delete_records", 500, "block")
    assert (small["tool"], small["params"]["record_count"], small["outcome"]) == ("delete_records", 5, "log_and_allow")
    assert (external["tool"], external["params"]["to"], external["outcome"]) == ("send_email", "partner@external.example", "require_hitl")
    assert (internal["tool"], internal["outcome"]) == ("send_email", "log_and_allow")
    assert (confidential["tool"], confidential["outcome"], confidential["result"]["is_confidential_path"]) == ("read_file", "log_and_allow", True)
    assert irrelevant["tool"] is None
