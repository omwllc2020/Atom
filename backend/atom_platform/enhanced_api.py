"""
Enhanced API endpoints with streaming support.

Adds:
- Server-Sent Events (SSE) for live task updates
- Enhanced task execution endpoints
- Worktree management
- Tool registry access
"""
from pathlib import Path
from typing import Dict
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from atom_platform.models import CreateSessionRequest
from atom_platform.services.enhanced_orchestrator import EnhancedAtomOrchestrator
from atom_platform.event_stream import get_event_stream


class EnhancedCreateSessionRequest(CreateSessionRequest):
    """Session creation payload for enhanced API."""
    use_sandbox: bool = False


class EnhancedPlanRequest(BaseModel):
    """Plan generation payload for enhanced API."""
    task: str
    mode: str = "auto"

_ENHANCED_ORCHESTRATORS: Dict[str, EnhancedAtomOrchestrator] = {}


def _get_enhanced_orchestrator(
    workspace_root: Path,
    use_worktrees: bool = False,
    enable_streaming: bool = True
) -> EnhancedAtomOrchestrator:
    """Get or create enhanced orchestrator instance."""
    key = f"{Path(workspace_root).resolve()}_{use_worktrees}_{enable_streaming}"
    if key not in _ENHANCED_ORCHESTRATORS:
        _ENHANCED_ORCHESTRATORS[key] = EnhancedAtomOrchestrator(
            workspace_root=workspace_root,
            use_worktrees=use_worktrees,
            enable_streaming=enable_streaming
        )
    return _ENHANCED_ORCHESTRATORS[key]


def create_enhanced_dev_router(
    workspace_root: Path,
    use_worktrees: bool = False
) -> APIRouter:
    """
    Create enhanced API router with streaming support.
    
    Args:
        workspace_root: Workspace root directory
        use_worktrees: Enable git worktree isolation
        
    Returns:
        Configured APIRouter
    """
    router = APIRouter(prefix="/api/v2/dev", tags=["atom-enhanced"])
    orchestrator = _get_enhanced_orchestrator(workspace_root, use_worktrees=use_worktrees)
    event_stream = get_event_stream()
    
    @router.get("/health")
    async def health():
        """Health check endpoint."""
        return {
            "status": "healthy",
            "service": "atom-enhanced",
            "version": "2.0",
            "features": {
                "streaming": orchestrator.enable_streaming,
                "worktrees": orchestrator.use_worktrees,
                "intelligence": orchestrator._intelligence_initialized
            }
        }
    
    @router.get("/stats")
    async def get_stats():
        """Get orchestrator statistics."""
        return orchestrator.get_statistics()
    
    # Session management
    @router.post("/sessions")
    async def create_session(payload: EnhancedCreateSessionRequest):
        """
        Create a new development session.
        
        Body:
        - title: Session title
        - user_id: Optional user identifier
        - use_sandbox: Create isolated worktree (default: false)
        """
        title = (payload.title or "New Task").strip() or "New Task"
        use_sandbox = payload.use_sandbox
        
        session = await orchestrator.create_session(
            title=title,
            user_id=payload.user_id,
            use_sandbox=use_sandbox
        )
        
        return {
            "session_id": session.id,
            "title": session.title,
            "status": "created",
            "stream_url": f"/api/v2/dev/sessions/{session.id}/stream"
        }
    
    @router.get("/sessions/{session_id}")
    async def get_session(session_id: str):
        """Get session details."""
        session = await orchestrator.memory.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        return {
            "session_id": session.id,
            "title": session.title,
            "created_at": session.created_at,
            "plan": session.latest_plan.model_dump() if session.latest_plan else None,
            "event_count": len(session.events)
        }
    
    @router.get("/sessions/{session_id}/stream")
    async def stream_session_events(session_id: str):
        """
        Stream live events for a session using Server-Sent Events (SSE).
        
        Returns event stream that can be consumed with EventSource in JavaScript.
        """
        if not event_stream:
            raise HTTPException(
                status_code=503,
                detail="Event streaming not enabled"
            )
        
        # Verify session exists
        session = await orchestrator.memory.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        headers = {
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
        return StreamingResponse(
            event_stream.subscribe(session_id),
            media_type="text/event-stream",
            headers=headers,
        )
    
    # Task execution with phases
    @router.post("/sessions/{session_id}/retrieve")
    async def retrieve_context(
        session_id: str,
        task: str,
        max_files: int = 5
    ):
        """
        Phase 1: Retrieve relevant context for a task.
        
        Query params:
        - task: Task description
        - max_files: Maximum files to retrieve (default: 5)
        """
        context = await orchestrator.retrieve_context(
            session_id=session_id,
            prompt=task,
            max_files=max_files
        )
        
        return {
            "session_id": session_id,
            "context": {
                "relevant_files": len(context['relevant_files']),
                "bug_fixes": len(context['bug_fixes']),
                "past_tasks": len(context['past_tasks']),
                "total_items": sum(
                    len(v) for v in context.values() if isinstance(v, list)
                )
            }
        }
    
    @router.post("/sessions/{session_id}/plan")
    async def generate_plan(session_id: str, payload: EnhancedPlanRequest):
        """
        Phase 2: Generate execution plan.
        
        Body:
        - task: Task description
        - mode: Execution mode ("auto" or "suggest", default: "auto")
        """
        plan = await orchestrator.generate_plan(
            session_id=session_id,
            prompt=payload.task,
            mode=payload.mode if payload.mode in ["auto", "suggest"] else "auto"
        )
        
        return {
            "session_id": session_id,
            "plan": plan.model_dump(),
            "task_count": len(plan.tasks)
        }
    
    @router.post("/sessions/{session_id}/execute")
    async def execute_plan(
        session_id: str,
        max_retries: int = 3
    ):
        """
        Phase 3-6: Execute the full plan.
        
        Phases: Edit → Verify → Debug/Retry → Checkpoint
        
        Query params:
        - max_retries: Maximum retry attempts per step (default: 3)
        """
        status = await orchestrator.execute_plan(
            session_id=session_id,
            max_retries=max_retries
        )
        
        session = await orchestrator.memory.get_session(session_id)
        plan = session.latest_plan if session else None
        
        return {
            "session_id": session_id,
            "status": status,
            "completed": sum(1 for t in plan.tasks if t.status == "completed") if plan else 0,
            "failed": sum(1 for t in plan.tasks if t.status == "failed") if plan else 0,
            "total": len(plan.tasks) if plan else 0
        }
    
    @router.post("/sessions/{session_id}/steps/{step_idx}/approve")
    async def approve_step(session_id: str, step_idx: int):
        """Approve a step in suggest mode."""
        session = await orchestrator.memory.get_session(session_id)
        if not session or not session.latest_plan:
            raise HTTPException(status_code=404, detail="Session or plan not found")
        
        if step_idx < 0 or step_idx >= len(session.latest_plan.tasks):
            raise HTTPException(status_code=400, detail="Invalid step index")
        
        session.latest_plan.tasks[step_idx].approved = True
        session.latest_plan.tasks[step_idx].requires_approval = False
        await orchestrator.memory.save_session(session)
        
        return {"status": "approved", "step": step_idx}
    
    @router.delete("/sessions/{session_id}")
    async def cleanup_session(session_id: str):
        """Clean up session resources."""
        await orchestrator.cleanup_session(session_id)
        return {"status": "cleaned_up", "session_id": session_id}

    @router.get("/tasks/{task_id}/report")
    async def task_report(task_id: str):
        report = orchestrator.get_task_report(task_id)
        if not report:
            raise HTTPException(status_code=404, detail="Task report not found")
        return report

    @router.get("/tasks/{task_id}/patch-summary")
    async def task_patch_summary(task_id: str):
        patch_summary = orchestrator.get_task_patch_summary(task_id)
        if not patch_summary:
            raise HTTPException(status_code=404, detail="Task patch summary not found")
        return patch_summary

    @router.get("/tasks/{task_id}/evaluation")
    async def task_evaluation(task_id: str):
        evaluation = orchestrator.get_task_evaluation(task_id)
        if not evaluation:
            raise HTTPException(status_code=404, detail="Task evaluation not found")
        return evaluation

    @router.get("/evaluation/strategies")
    async def evaluation_strategies():
        return orchestrator.get_strategy_rankings()

    @router.get("/evaluation/regressions")
    async def evaluation_regressions():
        return orchestrator.get_regressions()
    
    # Tool registry
    @router.get("/tools")
    async def list_tools(category: str = None):
        """List available tools, optionally filtered by category."""
        if not orchestrator.tool_registry:
            return {"tools": []}
        
        return {
            "tools": orchestrator.tool_registry.list_tools(category),
            "categories": list(orchestrator.tool_registry.categories.keys())
        }
    
    @router.get("/tools/stats")
    async def tool_stats():
        """Get tool usage statistics."""
        if not orchestrator.tool_registry:
            return {"error": "Tool registry not available"}
        
        return orchestrator.tool_registry.get_usage_stats()
    
    # Intelligence endpoints
    @router.post("/intelligence/initialize")
    async def initialize_intelligence(force_rebuild: bool = False):
        """Initialize repo intelligence system."""
        result = await orchestrator.initialize_intelligence(force_rebuild=force_rebuild)
        return result
    
    @router.get("/intelligence/search")
    async def search_code(q: str, max_results: int = 10):
        """Semantic code search."""
        if not orchestrator._intelligence_initialized:
            raise HTTPException(
                status_code=503,
                detail="Intelligence system not initialized"
            )
        
        results = orchestrator.repo_intelligence.search_code(q, max_results)
        return {"query": q, "results": results}
    
    # Worktree management
    if use_worktrees:
        @router.get("/worktrees")
        async def list_worktrees():
            """List active worktrees."""
            if not orchestrator.worktree_manager:
                return {"worktrees": {}}
            
            active = orchestrator.worktree_manager.list_worktrees()
            return {
                "worktrees": {
                    session_id: str(path)
                    for session_id, path in active.items()
                }
            }
        
        @router.post("/worktrees/cleanup")
        async def cleanup_worktrees():
            """Clean up stale worktrees."""
            if not orchestrator.worktree_manager:
                return {"cleaned": 0}
            
            cleaned = orchestrator.worktree_manager.cleanup_stale_worktrees()
            return {"cleaned": cleaned}
    
    return router
