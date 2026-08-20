from concurrent.futures import ThreadPoolExecutor


class TestApiRobustness:
    def test_health_check(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"
        assert response.json()["database"] == "ok"

    def test_invalid_pending_id_returns_clean_400(self, client):
        response = client.post("/pending/not-real/approve", json={})
        assert response.status_code == 400
        assert response.json()["error"] == "bad_request"
        assert "not found" in response.json()["detail"]
        assert "Traceback" not in response.text

    def test_concurrent_agent_runs(self, client):
        def run(index):
            return client.post(
                "/agent/run",
                json={"agent_id": f"concurrent-{index}", "task": "Delete 5 records"},
            )

        with ThreadPoolExecutor(max_workers=10) as executor:
            responses = list(executor.map(run, range(10)))
        assert all(response.status_code == 200 for response in responses)
        assert all(response.json()["outcome"] == "log_and_allow" for response in responses)
        sessions = [response.json()["session_id"] for response in responses]
        audit = client.get("/audit?outcome=log_and_allow").json()
        matching = [item for item in audit["items"] if item["session_id"] in sessions]
        assert len(matching) == 10
        assert len({item["id"] for item in matching}) == 10
        assert all(item["params"]["record_count"] == 5 for item in matching)

    def test_pending_reject_flow(self, client):
        response = client.post(
            "/agent/run",
            json={"agent_id": "reject", "task": "Email report to person@external.example"},
        ).json()
        rejected = client.post(f"/pending/{response['pending_id']}/reject", json={"note": "denied"})
        assert rejected.status_code == 200
        assert rejected.json()["status"] == "rejected"
        assert rejected.json()["resolver_note"] == "denied"
        assert rejected.json()["result"] is None

    def test_policy_endpoint_reflects_real_ruleset(self, client):
        response = client.get("/policy")
        assert response.status_code == 200
        payload = response.json()
        assert payload["default_action"] == "log_and_allow"
        assert [rule["id"] for rule in payload["rules"]] == [
            "bulk-delete-block",
            "external-email-hitl",
            "confidential-path-log",
        ]

    def test_request_id_header_present(self, client):
        for path in ("/health", "/policy", "/audit/stats"):
            response = client.get(path)
            assert response.status_code == 200
            assert response.headers.get("X-Request-ID")
