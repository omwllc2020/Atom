from pathlib import Path
from typing import Dict

from fastapi import APIRouter, HTTPException

from atom_platform.models import (
    CreateSessionRequest,
    DebugRequest,
    ExecuteCommandRequest,
    PlanRequest,
    ReadFileRequest,
    SessionExecuteRequest,
    SessionPlanRequest,
    WriteFileRequest,
)
from atom_platform.services.orchestrator import AtomDevelopmentOrchestrator

_ORCHESTRATORS: Dict[str, AtomDevelopmentOrchestrator] = {}


def _get_orchestrator(workspace_root: Path) -> AtomDevelopmentOrchestrator:
    key = str(Path(workspace_root).resolve())
    if key not in _ORCHESTRATORS:
        _ORCHESTRATORS[key] = AtomDevelopmentOrchestrator(workspace_root=Path(workspace_root))
    return _ORCHESTRATORS[key]


def create_dev_router(workspace_root: Path) -> APIRouter:
    router = APIRouter(prefix="/api/dev", tags=["atom-dev-platform"])
    orchestrator = _get_orchestrator(workspace_root)

    @router.get("/health")
    async def health():
        return {"status": "healthy", "service": "atom-dev-platform"}

    @router.get("/repo/summary")
    async def repo_summary():
        return orchestrator.get_project_summary()

    @router.get("/repo/search")
    async def repo_search(q: str):
        return {"query": q, "results": orchestrator.project_memory.search(q)}

    @router.get("/repo/architecture")
    async def repo_architecture():
        return orchestrator.project_memory.architecture_map()

    @router.get("/repo/files")
    async def repo_files():
        summary = orchestrator.get_project_summary()
        return {"files": summary.get("file_map", [])}

    @router.get("/repo/entrypoints")
    async def repo_entrypoints():
        summary = orchestrator.get_project_summary()
        return {
            "frontend_entrypoints": summary.get("frontend_entrypoints", []),
            "backend_entrypoints": summary.get("backend_entrypoints", [])
        }

    @router.get("/tasks/history")
    async def task_history():
        return orchestrator.get_task_history()

    # long-term memory endpoints
    @router.get("/memory/tasks")
    async def memory_tasks():
        return orchestrator.long_term.get_tasks()

    @router.get("/memory/fixes")
    async def memory_fixes():
        return orchestrator.long_term.get_fixes()

    @router.get("/memory/repo")
    async def memory_repo():
        return orchestrator.long_term.get_repo_patterns()

    @router.get("/memory/search")
    async def memory_search(q: str):
        return orchestrator.long_term.search(q)

    @router.post("/tasks/submit")
    async def submit_task(payload: CreateSessionRequest):
        title = (payload.title or "New Atom Task").strip() or "New Atom Task"
        session = await orchestrator.create_session(title=title, user_id=payload.user_id)
        return {"session_id": session.id, "title": session.title, "status": "created"}

    @router.post("/plan")
    async def generate_plan_for_session(payload: SessionPlanRequest):
        try:
            plan = await orchestrator.generate_plan(
                session_id=payload.session_id,
                prompt=payload.prompt,
                mode=getattr(payload, "mode", None),
            )
            return {"session_id": payload.session_id, "plan": plan.model_dump()}
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @router.post("/tasks/{session_id}/plan")
    async def generate_plan(session_id: str, payload: PlanRequest):
        try:
            plan = await orchestrator.generate_plan(
                session_id=session_id,
                prompt=payload.prompt,
                mode=payload.mode,
            )
            return {"session_id": session_id, "plan": plan.model_dump()}
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @router.post("/execute")
    async def execute_for_session(payload: SessionExecuteRequest):
        try:
            result, debug_suggestion = await orchestrator.execute_command(
                session_id=payload.session_id,
                command=payload.command,
                cwd=payload.cwd,
                timeout_seconds=payload.timeout_seconds,
            )
            return {
                "session_id": payload.session_id,
                "result": result.model_dump(),
                "debug": debug_suggestion.model_dump() if debug_suggestion else None,
            }
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @router.post("/tasks/{session_id}/execute")
    async def execute_steps(session_id: str, payload: ExecuteCommandRequest):
        try:
            result, debug_suggestion = await orchestrator.execute_command(
                session_id=session_id,
                command=payload.command,
                cwd=payload.cwd,
                timeout_seconds=payload.timeout_seconds,
            )
            return {
                "session_id": session_id,
                "result": result.model_dump(),
                "debug": debug_suggestion.model_dump() if debug_suggestion else None,
            }
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @router.post("/tasks/{session_id}/approve")
    async def approve_step(session_id: str, payload: dict):
        """Mark a specific step of the session plan as approved."""
        step = payload.get("step")
        if step is None or not isinstance(step, int):
            raise HTTPException(status_code=400, detail="missing or invalid 'step' integer")
        session = await orchestrator.get_session(session_id=session_id)
        if not session or not session.latest_plan:
            raise HTTPException(status_code=404, detail="Session or plan not found")
        if step < 0 or step >= len(session.latest_plan.tasks):
            raise HTTPException(status_code=400, detail="step index out of range")
        session.latest_plan.tasks[step].approved = True
        session.latest_plan.tasks[step].requires_approval = False
        await orchestrator.memory.append_event(session_id, "approval_granted", {"step": step})
        await orchestrator.memory.save_session(session)
        return {"status": "approved", "step": step}

    @router.post("/tasks/{session_id}/deny")
    async def deny_step(session_id: str, payload: dict):
        """Deny a pending approval request, marking the step as failed."""
        step = payload.get("step")
        if step is None or not isinstance(step, int):
            raise HTTPException(status_code=400, detail="missing or invalid 'step' integer")
        session = await orchestrator.get_session(session_id=session_id)
        if not session or not session.latest_plan:
            raise HTTPException(status_code=404, detail="Session or plan not found")
        if step < 0 or step >= len(session.latest_plan.tasks):
            raise HTTPException(status_code=400, detail="step index out of range")
        session.latest_plan.tasks[step].status = "failed"
        session.latest_plan.tasks[step].requires_approval = False
        await orchestrator.memory.append_event(session_id, "approval_denied", {"step": step})
        await orchestrator.memory.save_session(session)
        return {"status": "denied", "step": step}

    @router.get("/tasks/{session_id}/pending-action")
    async def pending_action(session_id: str):
        session = await orchestrator.get_session(session_id=session_id)
        if not session or not session.latest_plan:
            raise HTTPException(status_code=404, detail="Session or plan not found")
        pending = []
        for idx, t in enumerate(session.latest_plan.tasks):
            if t.requires_approval and not t.approved:
                pending.append({"step": idx, "title": t.title, "mode": t.mode})
        return {"pending": pending}

    @router.get("/tasks/{session_id}/progress")
    async def get_progress(session_id: str):
        session = await orchestrator.get_session(session_id=session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")

        total_steps = len(session.latest_plan.tasks) if session.latest_plan else 0
        completed_steps = (
            len([t for t in session.latest_plan.tasks if t.status == "completed"])
            if session.latest_plan
            else 0
        )
        failed_steps = (
            len([t for t in session.latest_plan.tasks if t.status == "failed"])
            if session.latest_plan
            else 0
        )
        return {
            "session_id": session_id,
            "status": "in_progress" if failed_steps == 0 else "needs_attention",
            "total_steps": total_steps,
            "completed_steps": completed_steps,
            "failed_steps": failed_steps,
            "events": [event.model_dump() for event in session.events],
            "plan": session.latest_plan.model_dump() if session.latest_plan else None,
        }

    @router.get("/tasks/{session_id}/status")
    async def get_task_status(session_id: str):
        return await get_progress(session_id)

    @router.post("/tasks/{session_id}/filesystem/write")
    async def write_file(session_id: str, payload: WriteFileRequest):
        session = await orchestrator.get_session(session_id=session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        try:
            path = orchestrator.filesystem_tool.write_text(payload.relative_path, payload.content)
            await orchestrator.memory.append_event(
                session_id, "file_written", {"relative_path": payload.relative_path}
            )
            return {"path": path, "status": "written"}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @router.post("/tasks/{session_id}/filesystem/read")
    async def read_file(session_id: str, payload: ReadFileRequest):
        session = await orchestrator.get_session(session_id=session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        try:
            content = orchestrator.filesystem_tool.read_text(payload.relative_path)
            return {"relative_path": payload.relative_path, "content": content}
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @router.post("/debug/suggest")
    async def suggest_debug(payload: DebugRequest):
        suggestion = orchestrator.debugger_agent.suggest_fix(
            command=payload.command,
            stderr=payload.stderr,
            stdout=payload.stdout or "",
        )
        return {"debug": suggestion.model_dump()}

    return router


def create_legacy_task_router(workspace_root: Path) -> APIRouter:
    """Compatibility routes for simple task workflow clients."""
    router = APIRouter(tags=["atom-dev-platform-legacy"])
    orchestrator = _get_orchestrator(workspace_root)

    @router.post("/tasks")
    async def create_task(payload: PlanRequest):
        session = await orchestrator.create_session(title=payload.prompt[:80] or "New Atom Task")
        plan = await orchestrator.generate_plan(
            session_id=session.id,
            prompt=payload.prompt,
            mode=payload.mode,
        )
        return {
            "task_id": session.id,
            "session_id": session.id,
            "status": "planned",
            "plan": plan.model_dump(),
        }

    @router.post("/tasks/{task_id}/execute")
    async def execute_task(task_id: str):
        session = await orchestrator.get_session(task_id)
        if not session:
            raise HTTPException(status_code=404, detail="Task not found")
        result, debug_suggestion = await orchestrator.execute_command(
            session_id=task_id,
            command="echo 'Executing starter workflow step'",
            cwd=None,
            timeout_seconds=30,
        )
        return {
            "task_id": task_id,
            "result": result.model_dump(),
            "debug": debug_suggestion.model_dump() if debug_suggestion else None,
        }

    # legacy approval endpoints mirror the dev router behavior
    @router.post("/tasks/{task_id}/approve")
    async def legacy_approve(task_id: str, payload: dict):
        step = payload.get("step")
        if step is None or not isinstance(step, int):
            raise HTTPException(status_code=400, detail="missing or invalid 'step' integer")
        session = await orchestrator.get_session(task_id)
        if not session or not session.latest_plan:
            raise HTTPException(status_code=404, detail="Task not found or no plan")
        if step < 0 or step >= len(session.latest_plan.tasks):
            raise HTTPException(status_code=400, detail="step index out of range")
        session.latest_plan.tasks[step].approved = True
        session.latest_plan.tasks[step].requires_approval = False
        await orchestrator.memory.append_event(task_id, "approval_granted", {"step": step})
        await orchestrator.memory.save_session(session)
        return {"status": "approved", "step": step}

    @router.post("/tasks/{task_id}/deny")
    async def legacy_deny(task_id: str, payload: dict):
        step = payload.get("step")
        if step is None or not isinstance(step, int):
            raise HTTPException(status_code=400, detail="missing or invalid 'step' integer")
        session = await orchestrator.get_session(task_id)
        if not session or not session.latest_plan:
            raise HTTPException(status_code=404, detail="Task not found or no plan")
        if step < 0 or step >= len(session.latest_plan.tasks):
            raise HTTPException(status_code=400, detail="step index out of range")
        session.latest_plan.tasks[step].status = "failed"
        session.latest_plan.tasks[step].requires_approval = False
        await orchestrator.memory.append_event(task_id, "approval_denied", {"step": step})
        # also emit step_failed so status queries know the step ended
        await orchestrator.memory.append_event(task_id, "step_failed", {"step": step, "reason": "denied"})
        await orchestrator.memory.save_session(session)
        return {"status": "denied", "step": step}

    @router.get("/tasks/{task_id}/pending-action")
    async def legacy_pending(task_id: str):
        session = await orchestrator.get_session(task_id)
        if not session or not session.latest_plan:
            raise HTTPException(status_code=404, detail="Task not found or no plan")
        pending = []
        for idx, t in enumerate(session.latest_plan.tasks):
            if t.requires_approval and not t.approved:
                pending.append({"step": idx, "title": t.title, "mode": t.mode})
        return {"pending": pending}

    @router.get("/tasks/{task_id}")
    async def task_status(task_id: str):
        session = await orchestrator.get_session(task_id)
        if not session:
            raise HTTPException(status_code=404, detail="Task not found")
        total_steps = len(session.latest_plan.tasks) if session.latest_plan else 0
        completed_steps = (
            len([t for t in session.latest_plan.tasks if t.status == "completed"])
            if session.latest_plan
            else 0
        )
        failed_steps = (
            len([t for t in session.latest_plan.tasks if t.status == "failed"])
            if session.latest_plan
            else 0
        )
        return {
            "task_id": task_id,
            "status": "in_progress" if failed_steps == 0 else "needs_attention",
            "total_steps": total_steps,
            "completed_steps": completed_steps,
            "failed_steps": failed_steps,
            "events": [event.model_dump() for event in session.events],
            "plan": session.latest_plan.model_dump() if session.latest_plan else None,
        }

    return router
