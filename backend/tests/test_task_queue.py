import asyncio
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch

import sys
import os
import importlib.util
# load the server module directly since `backend` isn't a proper package yet
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
# parent of backend (workspace root) must be on path for package imports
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
    orchestrator = server._get_orchestrator(server.DEV_WORKSPACE_DIR)

    async def _fast_generate_plan(session_id: str, prompt: str, mode: str = None):
        from atom_platform.models import DevelopmentPlan, PlanTask

        session = await orchestrator.get_session(session_id)
        if not session:
            raise ValueError("Session not found")
        plan = DevelopmentPlan(
            session_id=session_id,
            prompt=prompt,
            tasks=[
                PlanTask(
                    title="Queue test stub step",
                    description="Stubbed plan step for queue flow",
                    mode=mode or "safe-auto",
                )
            ],
        )
        session.latest_plan = plan
        await orchestrator.memory.save_session(session)
        await orchestrator.memory.append_event(session_id, "plan_generated", {"task_count": 1})
        return plan

    async def _fast_execute_task_plan(session_id: str, max_retries: int = 3):
        await orchestrator.memory.append_event(session_id, "task_status", {"status": "completed"})
        return {"status": "completed", "session_id": session_id}

    with patch.object(orchestrator, "generate_plan", new=_fast_generate_plan), patch.object(
        orchestrator, "execute_task_plan", new=_fast_execute_task_plan
    ):
        with TestClient(app) as c:
            yield c


def test_enqueue_and_process_tasks(client):
    # submit two simple "analysis" tasks via dev API; responses include session_id
    res1 = client.post("/api/dev/tasks/submit", json={"title": "Test task 1"})
    assert res1.status_code == 200
    task1 = res1.json()["session_id"]
    # generate a plan for the session so worker can execute
    plan1 = client.post(f"/api/dev/tasks/{task1}/plan", json={"prompt": "Analyze repo"})
    assert plan1.status_code == 200

    res2 = client.post("/api/dev/tasks/submit", json={"title": "Test task 2"})
    assert res2.status_code == 200
    task2 = res2.json()["session_id"]
    plan2 = client.post(f"/api/dev/tasks/{task2}/plan", json={"prompt": "Analyze repo"})
    assert plan2.status_code == 200

    # enqueue both tasks using the new queue endpoint
    en1 = client.post(f"/api/tasks/{task1}/enqueue")
    assert en1.status_code == 200
    en2 = client.post(f"/api/tasks/{task2}/enqueue")
    assert en2.status_code == 200

    # queue should list both tasks in order
    queue_resp = client.get("/api/queue")
    assert queue_resp.status_code == 200
    queue_list = queue_resp.json()["queue"]
    assert task1 in queue_list and task2 in queue_list

    # wait until queue empties; give timeout to avoid hanging test
    import time
    for _ in range(20):
        queue_resp = client.get("/api/queue")
        if not queue_resp.json()["queue"]:
            break
        time.sleep(0.1)
    assert queue_resp.json()["queue"] == []

    # give extra time for worker to process tasks fully
    for _ in range(20):
        all_done = True
        for tid in (task1, task2):
            status_resp = client.get(f"/api/dev/tasks/{tid}/status")
            assert status_resp.status_code == 200
            status_json = status_resp.json()
            if not any(ev.get("type") == "task_status" for ev in status_json.get("events", [])):
                all_done = False
                break
        if all_done:
            break
        time.sleep(0.1)

    # verify that both sessions have a completed or in_progress status and events logged
    for tid in (task1, task2):
        status_resp = client.get(f"/api/dev/tasks/{tid}/status")
        assert status_resp.status_code == 200
        status_json = status_resp.json()
        assert "events" in status_json
        assert any(ev.get("type") == "task_status" for ev in status_json["events"])
