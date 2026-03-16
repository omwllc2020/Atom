import pytest
from fastapi.testclient import TestClient
import sys, os, importlib.util
import asyncio
from unittest.mock import patch

from atom_platform.models import DevelopmentPlan, PlanTask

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
    orchestrator = server._get_orchestrator(server.DEV_WORKSPACE_DIR)

    async def _fast_generate_plan(session_id: str, prompt: str, mode: str = None):
        session = await orchestrator.get_session(session_id)
        if not session:
            raise ValueError("Session not found")
        plan = DevelopmentPlan(
            session_id=session_id,
            prompt=prompt,
            tasks=[
                PlanTask(
                    title="Understand requirements",
                    description="Analyze request and determine next action",
                    mode=mode or "safe-auto",
                )
            ],
        )
        session.latest_plan = plan
        await orchestrator.memory.save_session(session)
        await orchestrator.memory.append_event(session_id, "plan_generated", {"task_count": 1})
        return plan

    async def _store_artifacts(session_id: str):
        orchestrator.task_memory.set_report(
            session_id,
            {
                "task_id": session_id,
                "task_goal": "Generate report artifacts",
                "final_status": "completed",
                "commands_run": [],
                "verification_results": [],
                "errors_encountered": [],
                "retries_attempted": 0,
                "commit_rollback_outcome": "not_applicable",
                "why_changes_made": "test stub execution",
                "artifact_references": [],
            },
        )
        orchestrator.task_memory.set_patch_summary(
            session_id,
            {
                "task_id": session_id,
                "file_changes": [],
                "review_summary": "stubbed",
            },
        )
        orchestrator.task_memory.set_evaluation(
            session_id,
            {
                "task_id": session_id,
                "score": 100,
                "grade": "A",
                "breakdown": {"correctness": 100, "completeness": 100},
            },
        )
        await orchestrator.memory.append_event(session_id, "task_report_generated", {"task_id": session_id})
        await orchestrator.memory.append_event(session_id, "task_evaluation_generated", {"task_id": session_id})

    async def _fast_execute_task_plan(session_id: str, max_retries: int = 3):
        session = await orchestrator.get_session(session_id)
        if not session or not session.latest_plan:
            return {"status": "missing_plan", "session_id": session_id}

        mode = session.latest_plan.tasks[0].mode
        if mode == "suggest" and not session.latest_plan.tasks[0].approved:
            session.latest_plan.tasks[0].requires_approval = True
            await orchestrator.memory.save_session(session)
            await orchestrator.memory.append_event(session_id, "pending_approval", {"step": 0})
            # Simulate worker waiting for approval/denial.
            for _ in range(60):
                refreshed = await orchestrator.get_session(session_id)
                if not refreshed or not refreshed.latest_plan:
                    break
                step = refreshed.latest_plan.tasks[0]
                if step.approved:
                    await orchestrator.memory.append_event(session_id, "step_verified", {"step": 0, "verified": True})
                    await _store_artifacts(session_id)
                    return {"status": "completed", "session_id": session_id}
                if step.status == "failed":
                    await orchestrator.memory.append_event(session_id, "step_failed", {"step": 0})
                    return {"status": "failed", "session_id": session_id}
                await asyncio.sleep(0.05)
            return {"status": "pending_approval", "session_id": session_id}

        await orchestrator.memory.append_event(session_id, "step_verified", {"step": 0, "verified": True})
        await _store_artifacts(session_id)
        return {"status": "completed", "session_id": session_id}

    with patch.object(orchestrator, "generate_plan", new=_fast_generate_plan), patch.object(
        orchestrator, "execute_task_plan", new=_fast_execute_task_plan
    ):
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


def test_task_report_and_patch_summary_endpoints(client):
    res = client.post("/api/dev/tasks/submit", json={"title": "Report task"})
    assert res.status_code == 200
    sid = res.json()["session_id"]

    plan_resp = client.post(
        f"/api/dev/tasks/{sid}/plan",
        json={"prompt": "Generate report artifacts", "mode": "safe-auto"},
    )
    assert plan_resp.status_code == 200

    enq = client.post(f"/api/tasks/{sid}/enqueue")
    assert enq.status_code == 200

    import time
    status_payload = {}
    for _ in range(40):
        status_payload = client.get(f"/api/dev/tasks/{sid}/status").json()
        if any(ev.get("type") == "task_report_generated" for ev in status_payload.get("events", [])):
            break
        time.sleep(0.1)

    assert any(ev.get("type") == "task_report_generated" for ev in status_payload.get("events", []))
    assert any(ev.get("type") == "task_evaluation_generated" for ev in status_payload.get("events", []))

    report_resp = client.get(f"/api/dev/tasks/{sid}/report")
    assert report_resp.status_code == 200
    report = report_resp.json()
    assert report["task_id"] == sid
    assert "task_goal" in report
    assert "final_status" in report
    assert "commands_run" in report
    assert "verification_results" in report
    assert "errors_encountered" in report
    assert "retries_attempted" in report
    assert "commit_rollback_outcome" in report
    assert "why_changes_made" in report
    assert "artifact_references" in report

    patch_resp = client.get(f"/api/dev/tasks/{sid}/patch-summary")
    assert patch_resp.status_code == 200
    patch = patch_resp.json()
    assert patch["task_id"] == sid
    assert "file_changes" in patch
    assert "review_summary" in patch

    # Legacy compatibility aliases
    legacy_report = client.get(f"/tasks/{sid}/report")
    assert legacy_report.status_code == 200
    legacy_patch = client.get(f"/tasks/{sid}/patch-summary")
    assert legacy_patch.status_code == 200

    eval_resp = client.get(f"/api/dev/tasks/{sid}/evaluation")
    assert eval_resp.status_code == 200
    evaluation = eval_resp.json()
    assert evaluation["task_id"] == sid
    assert "score" in evaluation
    assert "grade" in evaluation
    assert "breakdown" in evaluation

    legacy_eval = client.get(f"/tasks/{sid}/evaluation")
    assert legacy_eval.status_code == 200

    strategies_resp = client.get("/api/dev/evaluation/strategies")
    assert strategies_resp.status_code == 200
    assert "strategies" in strategies_resp.json()

    regressions_resp = client.get("/api/dev/evaluation/regressions")
    assert regressions_resp.status_code == 200
    assert "regressions" in regressions_resp.json()

