from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_full_incident_lifecycle():
    # 1. Faulty run -> auto incident
    r = client.post("/api/runs", json={"goal": "what is signoz",
                                        "fault_mode": "tool_timeout"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "failure"
    incident_id = body["incident_id"]
    assert incident_id

    # 2. Incident has evidence + proposal
    inc = client.get(f"/api/incidents/{incident_id}").json()
    assert inc["fault_type"] == "tool_timeout"
    assert len(inc["evidence"]) >= 1
    assert inc["proposal"] is not None
    proposal_id = inc["proposal"]["id"]

    # 3. Approve -> replay -> recovery
    ap = client.post(f"/api/remediations/{proposal_id}/approve",
                     json={"actor": "tester"}).json()
    assert ap["success"] is True

    # 4. Before/after comparison
    comp = client.get(f"/api/incidents/{incident_id}/comparison").json()
    assert comp["before"]["status"] == "failure"
    assert comp["after"]["status"] == "success"
    assert comp["recovered"] is True
