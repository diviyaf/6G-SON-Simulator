import json
import time

import pytest
from fastapi.testclient import TestClient

from son.api import create_app
from son.config import Config

KEY = {"X-Operator-Key": "secret"}
BRIEF = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "get_network_brief", "arguments": {}}}


@pytest.fixture
def client():
    app = create_app(Config(scenario="outage", operator_key="secret", tick_seconds=60, allowed_hosts=["localhost"], claude_ready=False))
    with TestClient(app, base_url="http://localhost") as c:
        yield c


def test_state_and_catalog(client):
    s = client.get("/api/state").json()
    assert len(s["cells"]) == 26 and len(s["users"]["x"]) == 340 and s["series"]
    assert len(client.get("/api/catalog").json()["tools"]) == 10


def test_tools_over_http(client):
    r = client.post("/api/tools/get_network_brief", json={}).json()
    assert r["cells"]["down"] == 1 and "self_healing" in r["next_step"]
    assert client.post("/api/tools/nope", json={}).status_code == 404
    assert client.post("/api/tools/inspect_cell", json={"cell": 3}).json()["status"] == "invalid"


@pytest.mark.parametrize("method, path, body", [
    ("POST", "/api/operator/scenario", {"scenario": "night"}), ("PATCH", "/api/operator/settings", {"mode": "full"}), ("PUT", "/api/operator/goal", {"intent": "energy", "target": 30}),
    ("POST", "/api/operator/changes/CHG-0001/approve", None), ("POST", "/api/operator/claude", {"prompt": "x"}), ("DELETE", "/api/operator/claude", None)])
def test_controls_need_the_operator_key(client, method, path, body):
    assert client.request(method, path, json=body).status_code == 401
    assert client.request(method, path, json=body, headers={"X-Operator-Key": "wrong"}).status_code == 401


def test_approval_flow(client):
    assert client.patch("/api/operator/settings", json={"mode": "advise"}, headers=KEY).status_code == 204
    r = client.post("/api/tools/propose_change", json={"actions": [{"type": "set_offset", "cell": "M3B", "value": 1}], "reason": "t"}, headers={"X-Agent-Name": "Healer"}).json()
    assert r["status"] == "awaiting_approval" and r["agent"] == "Healer (external)"
    url = f"/api/operator/changes/{r['change']}/approve"
    assert client.post(url, headers=KEY).status_code == 204 and client.post(url, headers=KEY).status_code == 409
    assert next(c for c in client.get("/api/state").json()["cells"] if c["id"] == "M3B")["offset"] == 1


def test_goal_limits(client):
    assert client.put("/api/operator/goal", json={"intent": "energy", "target": 900}, headers=KEY).status_code == 422
    assert client.put("/api/operator/goal", json={"intent": "energy", "target": 12}, headers=KEY).status_code == 204


def test_other_hosts_are_refused(client):
    assert client.get("/api/state", headers={"Host": "evil.example"}).status_code == 400


def test_claude_needs_a_key(client):
    assert client.post("/api/operator/claude", json={"prompt": "x"}, headers=KEY).status_code == 503
