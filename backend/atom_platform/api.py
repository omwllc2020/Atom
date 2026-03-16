from pathlib import Path
from typing import Dict

from fastapi import APIRouter, HTTPException

from atom_platform.models import (
    CreateSessionRequest,
    DebugRequest,
    ExecuteCommandRequest,
    PlanRequest,
    ProjectPlanRequest,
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

    @router.get("/memory/research")
    async def memory_research():
        return orchestrator.long_term.get_research()

    @router.get("/memory/search")
    async def memory_search(q: str):
        return orchestrator.long_term.search(q)

    # Repo Intelligence endpoints
    @router.post("/intelligence/initialize")
    async def initialize_intelligence(force_rebuild: bool = False):
        """Initialize or rebuild the repository intelligence system."""
        result = await orchestrator.initialize_repo_intelligence(force_rebuild=force_rebuild)
        return result
    
    @router.get("/intelligence/stats")
    async def intelligence_stats():
        """Get statistics about the repo intelligence system."""
        return orchestrator.get_intelligence_stats()
    
    @router.get("/intelligence/search")
    async def intelligence_search(q: str, max_results: int = 10):
        """Search for code using semantic similarity."""
        results = orchestrator.repo_intelligence.search_code(q, max_results=max_results)
        return {"query": q, "results": results}
    
    @router.get("/intelligence/context")
    async def get_context(task: str, max_files: int = 10):
        """Get relevant context for a task."""
        context = orchestrator.repo_intelligence.get_context_for_task(
            task_description=task,
            max_files=max_files
        )
        return context

    @router.post("/tasks/submit")
    async def submit_task(payload: CreateSessionRequest):
        title = (payload.title or "New Atom Task").strip() or "New Atom Task"
        session = await orchestrator.create_session(
            title=title,
            user_id=payload.user_id,
            use_worktree=payload.use_worktree
        )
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
        # Keep the worker from stalling on later suggest-mode steps.
        for idx in range(step + 1, len(session.latest_plan.tasks)):
            task = session.latest_plan.tasks[idx]
            if task.mode == "suggest":
                task.approved = True
                task.requires_approval = False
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

    @router.get("/tasks/{session_id}/report")
    async def get_task_report(session_id: str):
        report = orchestrator.get_task_report(session_id)
        if not report:
            raise HTTPException(status_code=404, detail="Task report not found")
        return report

    @router.get("/tasks/{session_id}/patch-summary")
    async def get_task_patch_summary(session_id: str):
        patch_summary = orchestrator.get_task_patch_summary(session_id)
        if not patch_summary:
            raise HTTPException(status_code=404, detail="Task patch summary not found")
        return patch_summary

    @router.get("/tasks/{session_id}/evaluation")
    async def get_task_evaluation(session_id: str):
        evaluation = orchestrator.get_task_evaluation(session_id)
        if not evaluation:
            raise HTTPException(status_code=404, detail="Task evaluation not found")
        return evaluation

    @router.get("/evaluation/strategies")
    async def get_evaluation_strategies():
        return orchestrator.get_strategy_rankings()

    @router.get("/evaluation/regressions")
    async def get_evaluation_regressions():
        return orchestrator.get_regressions()

    @router.post("/projects/plan")
    async def create_project_plan(payload: ProjectPlanRequest):
        goal = (payload.goal or "").strip()
        if not goal:
            raise HTTPException(status_code=400, detail="goal is required")
        return orchestrator.plan_project(goal)

    @router.get("/projects")
    async def list_projects():
        return orchestrator.list_projects()

    @router.get("/projects/{project_id}")
    async def get_project(project_id: str):
        project = orchestrator.get_project(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        return project

    @router.get("/projects/{project_id}/milestones")
    async def get_project_milestones(project_id: str):
        milestones = orchestrator.get_project_milestones(project_id)
        if milestones is None:
            raise HTTPException(status_code=404, detail="Project not found")
        return milestones

    @router.post("/projects/{project_id}/milestones/{milestone_id}/execute")
    async def execute_project_milestone(project_id: str, milestone_id: str):
        try:
            return await orchestrator.execute_project_milestone(project_id, milestone_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @router.post("/tasks/{session_id}/worktree/commit")
    async def commit_worktree(session_id: str, payload: dict):
        """Commit changes in a session's worktree."""
        message = payload.get("message", f"Commit for session {session_id}")
        result = await orchestrator.commit_worktree_changes(session_id, message)
        if not result.get('success', False):
            raise HTTPException(status_code=400, detail=result.get('error', 'Failed to commit'))
        return result

    @router.post("/tasks/{session_id}/worktree/merge")
    async def merge_worktree(session_id: str, payload: dict):
        """Merge a session's worktree branch into main."""
        target_branch = payload.get("target_branch", "main")
        strategy = payload.get("strategy", "merge")
        
        if strategy not in ["merge", "rebase"]:
            raise HTTPException(status_code=400, detail="strategy must be 'merge' or 'rebase'")
        
        result = await orchestrator.merge_worktree_to_main(session_id, target_branch, strategy)
        if not result.get('success', False):
            raise HTTPException(
                status_code=400,
                detail=result.get('error', 'Failed to merge'),
            )
        return result

    @router.post("/tasks/{session_id}/worktree/cleanup")
    async def cleanup_worktree(session_id: str, payload: dict):
        """Clean up a session's worktree."""
        force = payload.get("force", False)
        result = await orchestrator.cleanup_worktree(session_id, force)
        if not result.get('success', False):
            raise HTTPException(status_code=400, detail=result.get('error', 'Failed to cleanup'))
        return result

    @router.get("/tasks/{session_id}/worktree/diff")
    async def get_worktree_diff(session_id: str):
        """Get the diff of changes in a session's worktree."""
        session = await orchestrator.get_session(session_id=session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        if not session.worktree_enabled:
            raise HTTPException(status_code=400, detail="Worktree not enabled for this session")
        
        diff = orchestrator.worktree_manager.get_diff(session_id)
        return {"session_id": session_id, "diff": diff or ""}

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
        # Keep the worker from stalling on later suggest-mode steps.
        for idx in range(step + 1, len(session.latest_plan.tasks)):
            task = session.latest_plan.tasks[idx]
            if task.mode == "suggest":
                task.approved = True
                task.requires_approval = False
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

    @router.get("/tasks/{task_id}/report")
    async def legacy_task_report(task_id: str):
        report = orchestrator.get_task_report(task_id)
        if not report:
            raise HTTPException(status_code=404, detail="Task report not found")
        return report

    @router.get("/tasks/{task_id}/patch-summary")
    async def legacy_patch_summary(task_id: str):
        patch_summary = orchestrator.get_task_patch_summary(task_id)
        if not patch_summary:
            raise HTTPException(status_code=404, detail="Task patch summary not found")
        return patch_summary

    @router.get("/tasks/{task_id}/evaluation")
    async def legacy_task_evaluation(task_id: str):
        evaluation = orchestrator.get_task_evaluation(task_id)
        if not evaluation:
            raise HTTPException(status_code=404, detail="Task evaluation not found")
        return evaluation

    @router.get("/evaluation/strategies")
    async def legacy_evaluation_strategies():
        return orchestrator.get_strategy_rankings()

    @router.get("/evaluation/regressions")
    async def legacy_evaluation_regressions():
        return orchestrator.get_regressions()

    @router.post("/projects/plan")
    async def legacy_create_project_plan(payload: ProjectPlanRequest):
        goal = (payload.goal or "").strip()
        if not goal:
            raise HTTPException(status_code=400, detail="goal is required")
        return orchestrator.plan_project(goal)

    @router.get("/projects")
    async def legacy_list_projects():
        return orchestrator.list_projects()

    @router.get("/projects/{project_id}")
    async def legacy_get_project(project_id: str):
        project = orchestrator.get_project(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        return project

    @router.get("/projects/{project_id}/milestones")
    async def legacy_get_project_milestones(project_id: str):
        milestones = orchestrator.get_project_milestones(project_id)
        if milestones is None:
            raise HTTPException(status_code=404, detail="Project not found")
        return milestones

    @router.post("/projects/{project_id}/milestones/{milestone_id}/execute")
    async def legacy_execute_project_milestone(project_id: str, milestone_id: str):
        try:
            return await orchestrator.execute_project_milestone(project_id, milestone_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    return router
