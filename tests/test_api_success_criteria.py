class TestSuccessCriteria:
    def test_all_three_outcomes_fire_correctly(self, client):
        """All three outcomes (block, require_hitl, log_and_allow) fire correctly on matching tool calls."""
        responses = [
            client.post("/agent/run", json={"agent_id": "criteria", "task": "Delete 500 records"}),
            client.post("/agent/run", json={"agent_id": "criteria", "task": "Email to person@external.example"}),
            client.post("/agent/run", json={"agent_id": "criteria", "task": "Delete 5 records"}),
        ]
        assert [response.json()["outcome"] for response in responses] == [
            "block",
            "require_hitl",
            "log_and_allow",
        ]

    def test_bulk_delete_blocked_small_delete_allowed(self, client):
        """A bulk delete of 500 records is blocked; a delete of five records is allowed."""
        blocked = client.post("/agent/run", json={"agent_id": "criteria", "task": "Delete 500 records"}).json()
        allowed = client.post("/agent/run", json={"agent_id": "criteria", "task": "Delete 5 records"}).json()
        assert blocked["outcome"] == "block"
        assert allowed["outcome"] == "log_and_allow"
        assert allowed["result"] is not None

    def test_external_email_hitl_internal_email_allowed(self, client):
        """An email to an external domain pauses for HITL; an internal email goes through."""
        external = client.post("/agent/run", json={"agent_id": "criteria", "task": "Email report to person@external.example"}).json()
        internal = client.post("/agent/run", json={"agent_id": "criteria", "task": "Email report to person@aivar-innovations.com"}).json()
        assert external["outcome"] == "require_hitl"
        assert external["pending_id"]
        assert internal["outcome"] == "log_and_allow"

    def test_audit_log_captures_every_evaluated_action(self, client):
        """The audit log captures every evaluated action with outcome and matched rule."""
        tasks = ["Delete 500 records", "Delete 5 records", "Email report to person@external.example", "Read /reports/confidential/q3.pdf"]
        for task in tasks:
            assert client.post("/agent/run", json={"agent_id": "audit", "task": task}).status_code == 200
        audit = client.get("/audit?agent_id=audit").json()
        assert audit["total"] == 4
        assert {(item["outcome"], item["matched_rule"]) for item in audit["items"]} == {
            ("block", "bulk-delete-block"),
            ("log_and_allow", None),
            ("require_hitl", "external-email-hitl"),
            ("log_and_allow", "confidential-path-log"),
        }
        stats = client.get("/audit/stats").json()
        assert sum(stats["counts"].values()) == stats["total"]

    def test_dry_run_mode_bonus(self, client):
        """Bonus: dry run mode — actions are simulated and policy violations are reported without executing anything for real."""
        response = client.post(
            "/agent/run",
            json={"agent_id": "dry-run", "task": "Delete 500 records", "dry_run": True},
        ).json()
        assert response["outcome"] == "dry_run_block"
        audit = client.get(f"/audit?session_id={response['session_id']}").json()
        assert audit["total"] == 1
        assert audit["items"][0]["outcome"] == "dry_run_block"
