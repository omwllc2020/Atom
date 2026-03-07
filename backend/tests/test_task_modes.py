import pytest
from fastapi.testclient import TestClient
import sys, os, importlib.util

# load the server module the same way other tests do
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
workspace_root = os.path.abspath(os.path.join(backend_dir, ".."))
for p in (workspace_root, backend_dir):
    if p not in sys.path:
        sys.path.insert(0, p)
server_path = os.path.join(backend_dir, "server.py")
spec = importlib.util.spec_from_file_location("server", server_path)
server = importlib.util.module_from_spec(spec)
loader = spec.loader
assert loader is not None
loader.exec_module(server)
app = server.app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_plan_request_with_mode(client):
    # create a plan via legacy /api/tasks endpoint including a mode
    res = client.post("/tasks", json={"prompt": "Investigate mode", "mode": "suggest"})
    assert res.status_code == 200
    data = res.json()
    assert "plan" in data
    plan = data["plan"]
    assert isinstance(plan.get("tasks"), list)
    # each task should reflect the mode and default approval flags
    for t in plan["tasks"]:
        assert t.get("mode") == "suggest"
        assert t.get("requires_approval") is False
        assert t.get("approved") is False


def test_plan_request_default_mode(client):
    res = client.post("/tasks", json={"prompt": "Another task"})
    assert res.status_code == 200
    plan = res.json()["plan"]
    for t in plan["tasks"]:
        assert t.get("mode") == "safe-auto"


def test_suggest_mode_pauses_and_can_be_approved(client):
    # create session and plan with suggest mode
    res = client.post("/api/dev/tasks/submit", json={"title": "Suggest task"})
    session_id = res.json()["session_id"]
    plan_resp = client.post(
        f"/api/dev/tasks/{session_id}/plan",
        json={"prompt": "Do something", "mode": "suggest"},
    )
    assert plan_resp.status_code == 200
    # enqueue the session
    enq = client.post(f"/api/tasks/{session_id}/enqueue")
    assert enq.status_code == 200

    # wait for pending_approval event
    import time
    for _ in range(30):
        status = client.get(f"/api/dev/tasks/{session_id}/status").json()
        if any(ev.get("type") == "pending_approval" for ev in status.get("events", [])):
            break
        time.sleep(0.1)
    assert any(ev.get("type") == "pending_approval" for ev in status.get("events", []))

    # check legacy pending-action endpoint returns the step
    pending = client.get(f"/tasks/{session_id}/pending-action")
    assert pending.status_code == 200
    assert pending.json()["pending"] == [{"step": 0, "title": "Understand requirements", "mode": "suggest"}]

    # now grant approval via the legacy endpoint
    appr = client.post(f"/tasks/{session_id}/approve", json={"step": 0})
    assert appr.status_code == 200

    # after approval the worker should resume and eventually verify the step
    for _ in range(30):
        status = client.get(f"/api/dev/tasks/{session_id}/status").json()
        if any(ev.get("type") == "step_verified" for ev in status.get("events", [])):
            break
        time.sleep(0.1)
    assert any(ev.get("type") == "step_verified" for ev in status.get("events", []))


def test_legacy_deny_stops_step(client):
    # create session in suggest mode and queue
    res = client.post("/api/dev/tasks/submit", json={"title": "Deny task"})
    sid = res.json()["session_id"]
    client.post(f"/api/dev/tasks/{sid}/plan", json={"prompt": "Do deny", "mode": "suggest"})
    client.post(f"/api/tasks/{sid}/enqueue")
    # wait for pending
    import time
    for _ in range(20):
        if any(ev.get("type") == "pending_approval" for ev in client.get(f"/api/dev/tasks/{sid}/status").json().get("events", [])):
            break
        time.sleep(0.1)
    # deny via legacy
    deny = client.post(f"/tasks/{sid}/deny", json={"step": 0})
    assert deny.status_code == 200
    # check session events contain approval_denied and step_failed
    status = client.get(f"/api/dev/tasks/{sid}/status").json()
    assert any(ev.get("type") == "approval_denied" for ev in status.get("events", []))
    assert any(ev.get("type") == "step_failed" for ev in status.get("events", []))

