import importlib.util
import os
import sys

import pytest
from fastapi.testclient import TestClient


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


def test_project_plan_and_milestones_flow(client):
    create_resp = client.post(
        "/api/dev/projects/plan",
        json={"goal": "Build roadmap planning and milestone execution with dependency handling"},
    )
    assert create_resp.status_code == 200
    project = create_resp.json()

    assert "id" in project
    assert "epics" in project and isinstance(project["epics"], list) and project["epics"]
    assert "milestones" in project and isinstance(project["milestones"], list) and project["milestones"]
    assert all(ms["status"] == "not_started" for ms in project["milestones"])

    project_id = project["id"]

    list_resp = client.get("/api/dev/projects")
    assert list_resp.status_code == 200
    listed = list_resp.json().get("projects", [])
    assert any(item.get("id") == project_id for item in listed)

    get_resp = client.get(f"/api/dev/projects/{project_id}")
    assert get_resp.status_code == 200
    fetched = get_resp.json()
    assert fetched["id"] == project_id

    milestones_resp = client.get(f"/api/dev/projects/{project_id}/milestones")
    assert milestones_resp.status_code == 200
    milestones = milestones_resp.json().get("milestones", [])
    assert milestones and len(milestones) == len(project["milestones"])

    first_milestone = sorted(milestones, key=lambda item: int(item.get("order", 0)))[0]
    assert "tasks" in first_milestone and first_milestone["tasks"]
    # dependent subtasks should be represented with depends_on lists
    assert all("depends_on" in t for t in first_milestone["tasks"])

    execute_resp = client.post(
        f"/api/dev/projects/{project_id}/milestones/{first_milestone['id']}/execute"
    )
    assert execute_resp.status_code == 200
    execution = execute_resp.json()

    assert execution["project_id"] == project_id
    assert execution["milestone_id"] == first_milestone["id"]
    assert "session_id" in execution
    assert execution["status"] in {"completed", "blocked"}

    after_resp = client.get(f"/api/dev/projects/{project_id}/milestones")
    assert after_resp.status_code == 200
    after = after_resp.json().get("milestones", [])
    updated = next(m for m in after if m["id"] == first_milestone["id"])
    assert updated["status"] in {"completed", "blocked"}


def test_legacy_project_endpoints(client):
    create_resp = client.post("/projects/plan", json={"goal": "Legacy project roadmap endpoint compatibility"})
    assert create_resp.status_code == 200
    project_id = create_resp.json()["id"]

    assert client.get("/projects").status_code == 200
    assert client.get(f"/projects/{project_id}").status_code == 200
    assert client.get(f"/projects/{project_id}/milestones").status_code == 200
