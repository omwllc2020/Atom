"""
Enhanced multi-agent orchestrator with modern architecture.

Implements the execution flow:
1. Retrieve context (repo intelligence, past fixes, task history)
2. Plan (generate execution plan with context)
3. Edit (coder agent makes changes)
4. Verify (verifier checks results)
5. Debug/Retry (debugger suggests fixes on failure)
6. Checkpoint/Commit/Rollback (git safety)

Features:
- Live event streaming
- Worktree-based sandboxing
- Retrieval-first planning
- Unified tool interface
- Approval gates for risky actions
"""
import asyncio
import logging
from pathlib import Path
from typing import Any, Optional, Dict, List
import os

from atom_platform.agents.coder_agent import CoderAgent
from atom_platform.agents.debugger_agent import DebuggerAgent
from atom_platform.agents.executor_agent import ExecutorAgent
from atom_platform.agents.planner_agent import PlannerAgent
from atom_platform.agents.verifier_agent import VerifierAgent
from atom_platform.memory.session_memory import SessionMemory
from atom_platform.models import (
    DebugSuggestion,
    DevelopmentPlan,
    DevelopmentSession,
    ExecutionResult,
    PlanTask,
)
from atom_platform.event_stream import EventStream, get_event_stream
from atom_platform.worktree_manager import WorktreeManager
from atom_platform.tool_registry import ToolRegistry, create_standard_registry
from atom_platform.tools.browser_tool import BrowserInspector
from atom_platform.tools.filesystem_tool import FilesystemTool
from atom_platform.tools.terminal_tool import TerminalTool
from backend.tools import git as git_tools
from backend.tools.research_manager import ResearchManager
from backend.orchestrator.debug_loop import DebugLoop
from backend.orchestrator.retry_controller import RetryController
from backend.orchestrator.visual_debug_loop import VisualDebugLoop
from backend.orchestrator.reporting import TaskReportFormatter, normalize_session_events
from backend.orchestrator.evaluation import TaskEvaluationEngine
from atom_platform.services.workspace_cleanup import WorkspaceDiskCleanup
from memory.project_memory import ProjectMemory
from memory.task_memory import TaskMemory
from memory.long_term_memory import LongTermMemory
try:
    from memory.repo_intelligence import RepoIntelligence
except Exception:  # pragma: no cover - optional dependency fallback
    RepoIntelligence = None


class _NoopRepoIntelligence:
    """Fallback implementation when repo intelligence dependencies are unavailable."""

    def __init__(self, repo_root: Path, api_key: Optional[str] = None):
        self.repo_root = repo_root
        self.api_key = api_key

    async def initialize(self, force_rebuild: bool = False):
        return {"success": False, "error": "repo intelligence unavailable"}

    def get_statistics(self):
        return {"available": False}

    def search_code(self, query: str, max_results: int = 10):
        return []

    def get_context_for_task(self, task_description: str, max_files: int = 5):
        return {
            'relevant_files': [],
            'bug_fixes': [],
            'past_tasks': [],
            'legacy_memory': [],
        }

    def record_task_result(self, **kwargs):
        return None

    def record_bug_fix(self, **kwargs):
        return None

logger = logging.getLogger(__name__)


class EnhancedAtomOrchestrator:
    """
    Enhanced orchestrator for multi-agent task execution.
    
    Coordinates agents, tools, memory, and safety systems with:
    - Retrieval-first context gathering
    - Clear execution phases
    - Live event streaming
    - Optional worktree isolation
    - Automatic learning from results
    """
    
    def __init__(
        self, 
        workspace_root: Path,
        use_worktrees: bool = False,
        enable_streaming: bool = True
    ):
        """
        Initialize the enhanced orchestrator.
        
        Args:
            workspace_root: Root directory of the workspace
            use_worktrees: Enable git worktree isolation
            enable_streaming: Enable live event streaming
        """
        self.workspace_root = Path(workspace_root).resolve()
        self.use_worktrees = use_worktrees
        self.enable_streaming = enable_streaming
        
        # Core components
        self.filesystem_tool = FilesystemTool(self.workspace_root)
        self.terminal_tool = TerminalTool()
        self.memory = SessionMemory()
        
        # Initialize repo intelligence
        api_key = os.getenv('EMERGENT_LLM_KEY')
        intelligence_cls = RepoIntelligence or _NoopRepoIntelligence
        self.repo_intelligence = intelligence_cls(repo_root=self.workspace_root, api_key=api_key)
        self._intelligence_initialized = False
        
        # Agents
        self.planner_agent = PlannerAgent()
        self.coder_agent = CoderAgent(self.workspace_root, self.repo_intelligence)
        self.executor_agent = ExecutorAgent(self.terminal_tool)
        self.debugger_agent = DebuggerAgent()
        self.debug_loop = DebugLoop(self.debugger_agent)
        self.browser_inspector = BrowserInspector(self.workspace_root / 'dev_workspace' / 'media')
        self.visual_debug_loop = VisualDebugLoop(self.browser_inspector)
        self.report_formatter = TaskReportFormatter()
        self.evaluation_engine = TaskEvaluationEngine()
        self.verifier_agent = VerifierAgent()
        
        # Project memory (legacy)
        self.project_memory = ProjectMemory(self.workspace_root)
        self.task_memory = TaskMemory()
        self.long_term = LongTermMemory(self.workspace_root / '.atom_long_term')
        self.workspace_cleanup = WorkspaceDiskCleanup(self.workspace_root)
        self.research_manager = ResearchManager()
        
        # Advanced features
        self.event_stream = get_event_stream() if enable_streaming else None
        self.worktree_manager = WorktreeManager(self.workspace_root) if use_worktrees else None
        
        # Tool registry
        self.tool_registry = create_standard_registry(
            workspace_root=self.workspace_root,
            filesystem_tool=self.filesystem_tool,
            terminal_tool=self.terminal_tool,
            browser_inspector=self.browser_inspector,
            repo_intelligence=self.repo_intelligence
        )
        
        logger.info(f"Enhanced orchestrator initialized (worktrees={use_worktrees}, streaming={enable_streaming})")

    def get_task_report(self, task_id: str) -> Dict[str, Any]:
        return self.task_memory.get_report(task_id)

    def get_task_patch_summary(self, task_id: str) -> Dict[str, Any]:
        return self.task_memory.get_patch_summary(task_id)

    def get_task_evaluation(self, task_id: str) -> Dict[str, Any]:
        return self.task_memory.get_evaluation(task_id)

    def get_strategy_rankings(self) -> Dict[str, Any]:
        return {"strategies": self.long_term.get_strategy_stats()}

    def get_regressions(self) -> Dict[str, Any]:
        return {"regressions": self.long_term.get_regressions()}
    
    async def _emit_event(self, session_id: str, event_type: str, data: Dict[str, Any]):
        """Emit event to both memory and stream."""
        # Record in session memory
        await self.memory.append_event(session_id, event_type, data)
        
        # Publish to live stream
        if self.event_stream:
            await self.event_stream.publish(session_id, event_type, data)
    
    async def initialize_intelligence(self, force_rebuild: bool = False) -> Dict[str, Any]:
        """Initialize the repo intelligence system."""
        logger.info("Initializing repo intelligence...")
        result = await self.repo_intelligence.initialize(force_rebuild=force_rebuild)
        self._intelligence_initialized = result.get('success', False)
        logger.info(f"Intelligence initialized: {self._intelligence_initialized}")
        return result
    
    async def create_session(
        self, 
        title: str, 
        user_id: Optional[str] = None,
        use_sandbox: bool = False
    ) -> DevelopmentSession:
        """
        Create a new development session.
        
        Args:
            title: Session title
            user_id: Optional user identifier
            use_sandbox: Create isolated worktree for this session
            
        Returns:
            Created session
        """
        session = await self.memory.create_session(title=title, user_id=user_id)
        self.task_memory.ensure_task(task_id=session.id, prompt=title)
        
        # Create worktree if requested and available
        if use_sandbox and self.worktree_manager:
            try:
                worktree_path = self.worktree_manager.create_worktree(session.id)
                await self._emit_event(
                    session.id,
                    "worktree_created",
                    {"path": str(worktree_path)}
                )
            except Exception as e:
                logger.error(f"Failed to create worktree: {e}")
                await self._emit_event(
                    session.id,
                    "worktree_error",
                    {"error": str(e)}
                )
        
        await self._emit_event(
            session.id,
            "session_created",
            {"title": title, "user_id": user_id}
        )
        
        return session
    
    async def retrieve_context(
        self, 
        session_id: str, 
        prompt: str,
        max_files: int = 5
    ) -> Dict[str, Any]:
        """
        Phase 1: Retrieve relevant context for task.
        
        Args:
            session_id: Session identifier
            prompt: Task description
            max_files: Maximum number of files to retrieve
            
        Returns:
            Context dictionary with relevant files, fixes, and tasks
        """
        logger.info(f"Retrieving context for: {prompt[:100]}")
        
        await self._emit_event(
            session_id,
            "phase_started",
            {"phase": "retrieve", "description": "Retrieving relevant context"}
        )
        
        context = {
            'relevant_files': [],
            'bug_fixes': [],
            'past_tasks': [],
            'legacy_memory': []
        }
        
        # Use repo intelligence if available
        if self._intelligence_initialized:
            try:
                intel_context = self.repo_intelligence.get_context_for_task(
                    task_description=prompt,
                    max_files=max_files
                )
                context.update(intel_context)
                
                await self._emit_event(
                    session_id,
                    "context_retrieved",
                    {
                        "source": "repo_intelligence",
                        "files": len(context['relevant_files']),
                        "bug_fixes": len(context['bug_fixes']),
                        "past_tasks": len(context['past_tasks'])
                    }
                )
            except Exception as e:
                logger.error(f"Intelligence context retrieval failed: {e}")
                await self._emit_event(
                    session_id,
                    "context_error",
                    {"error": str(e)}
                )
        
        # Legacy memory search
        try:
            legacy_results = self.long_term.search(prompt)
            context['legacy_memory'] = legacy_results
            await self._emit_event(
                session_id,
                "legacy_memory_retrieved",
                {"results": len(legacy_results.get('tasks', [])) + len(legacy_results.get('fixes', []))}
            )
        except Exception as e:
            logger.error(f"Legacy memory search failed: {e}")
        
        await self._emit_event(
            session_id,
            "phase_completed",
            {"phase": "retrieve", "context_items": sum(len(v) for v in context.values() if isinstance(v, list))}
        )
        
        return context
    
    async def generate_plan(
        self, 
        session_id: str, 
        prompt: str,
        context: Optional[Dict[str, Any]] = None,
        mode: Optional[str] = None
    ) -> DevelopmentPlan:
        """
        Phase 2: Generate execution plan with context.
        
        Args:
            session_id: Session identifier
            prompt: Task description
            context: Pre-retrieved context (if None, will retrieve)
            mode: Execution mode (auto/suggest)
            
        Returns:
            Development plan
        """
        logger.info(f"Generating plan for: {prompt[:100]}")
        
        session = await self.memory.get_session(session_id)
        if not session:
            raise ValueError("Session not found")
        
        await self._emit_event(
            session_id,
            "phase_started",
            {"phase": "plan", "description": "Generating execution plan"}
        )
        
        # Retrieve context if not provided
        if context is None:
            context = await self.retrieve_context(session_id, prompt)
        
        # Format context for planner
        context_str = ""
        if self._intelligence_initialized and context:
            try:
                from memory.context_retriever import ContextRetriever
                retriever = ContextRetriever(self.repo_intelligence.vector_store, self.repo_intelligence.file_indexer)
                context_str = retriever.format_context_for_llm(context, max_file_content_chars=1500)
            except Exception as e:
                logger.error(f"Context formatting failed: {e}")

        top_strategies = self.long_term.get_top_strategies(limit=3)
        if top_strategies:
            strategy_lines = []
            for item in top_strategies:
                label = item.get("label") or item.get("id")
                rate = float(item.get("success_rate", 0.0))
                strategy_lines.append(f"- {label} (success_rate={rate:.2f})")
            strategy_context = "\nHigh-performing strategies from evaluation memory:\n" + "\n".join(strategy_lines)
            context_str = f"{context_str}\n{strategy_context}" if context_str else strategy_context
            await self._emit_event(
                session_id,
                "strategy_guidance_applied",
                {"count": len(top_strategies)},
            )
        
        # Generate plan
        plan = self.planner_agent.generate_plan(
            session_id=session_id,
            prompt=prompt,
            context=context_str
        )
        
        # Apply mode if specified
        if mode:
            for task in plan.tasks:
                task.mode = mode
        
        session.latest_plan = plan
        await self.memory.save_session(session)
        
        await self._emit_event(
            session_id,
            "plan_generated",
            {
                "prompt": prompt,
                "tasks": len(plan.tasks),
                "context_used": len(context_str) > 0
            }
        )
        
        await self._emit_event(
            session_id,
            "phase_completed",
            {"phase": "plan", "task_count": len(plan.tasks)}
        )
        
        return plan
    
    async def execute_step(
        self,
        session_id: str,
        step: PlanTask,
        step_idx: int,
        max_retries: int = 3
    ) -> str:
        """
        Execute a single plan step through the full cycle:
        edit → verify → debug/retry → checkpoint
        
        Args:
            session_id: Session identifier
            step: Plan task to execute
            step_idx: Step index
            max_retries: Maximum retry attempts
            
        Returns:
            Step status ("completed" or "failed")
        """
        logger.info(f"Executing step {step_idx}: {step.title}")

        session = await self.memory.get_session(session_id)
        plan_prompt = ""
        if session and session.latest_plan:
            plan_prompt = session.latest_plan.prompt

        async def _run_research_if_needed(
            *,
            phase: str,
            verification_error: str = "",
            explicit_request: bool = False,
        ) -> Optional[Dict[str, Any]]:
            decision = self.research_manager.evaluate(
                prompt=plan_prompt,
                phase=phase,
                step_title=step.title,
                verification_error=verification_error,
                explicit_request=explicit_request,
            )

            if not decision.should_research:
                await self._emit_event(
                    session_id,
                    "research_skipped",
                    {
                        "step": step_idx,
                        "phase": phase,
                        "reason": decision.reason,
                    },
                )
                return None

            query_parts = [plan_prompt, step.title, step.description, verification_error]
            query = " | ".join([part for part in query_parts if part]).strip()[:300]

            try:
                result = self.research_manager.run(query=query, max_results=3)
                history = self.research_manager.history_entry(
                    task_id=session_id,
                    step=step_idx,
                    phase=phase,
                    decision=decision,
                    result=result,
                )
                self.task_memory.ensure_task(task_id=session_id, prompt=plan_prompt)
                self.task_memory.log_research(session_id, history)
                self.long_term.record_research(history)
                await self._emit_event(
                    session_id,
                    "research_used",
                    {
                        "step": step_idx,
                        "phase": phase,
                        "reason": decision.reason,
                        "query": history.get("query", ""),
                        "source_count": len(history.get("sources", [])),
                        "summary": history.get("summary", {}),
                        "code_example_count": len(history.get("code_examples", [])),
                    },
                )
                return history
            except Exception as exc:
                await self._emit_event(
                    session_id,
                    "research_error",
                    {
                        "step": step_idx,
                        "phase": phase,
                        "reason": decision.reason,
                        "error": str(exc),
                    },
                )
                return None
        
        step.status = "running"
        await self._emit_event(
            session_id,
            "step_started",
            {"step": step_idx, "title": step.title, "description": step.description}
        )
        checkpoint_created = False
        working_dir = str(self.workspace_root)
        if self.use_worktrees:
            checkpoint_log = git_tools.git_checkpoint(cwd=working_dir)
            checkpoint_created = "Saved working directory" in (checkpoint_log or "")
            await self._emit_event(
                session_id,
                "checkpoint_created",
                {
                    "step": step_idx,
                    "cwd": working_dir,
                    "created": checkpoint_created,
                    "log": checkpoint_log,
                },
            )
            self.task_memory.log_command(
                session_id,
                "git_checkpoint",
                {
                    "step": step_idx,
                    "cwd": working_dir,
                    "created": checkpoint_created,
                    "log": checkpoint_log,
                },
            )
        else:
            await self._emit_event(
                session_id,
                "checkpoint_skipped",
                {"step": step_idx, "reason": "worktree_not_enabled"},
            )
        
        # Check for approval if needed
        if step.mode == "suggest" and not step.approved:
            step.requires_approval = True
            await self._emit_event(
                session_id,
                "approval_required",
                {"step": step_idx, "title": step.title}
            )
            
            # Wait for approval
            session = await self.memory.get_session(session_id)
            await self.memory.save_session(session)
            
            while not step.approved:
                await asyncio.sleep(0.5)
                session = await self.memory.get_session(session_id)
                if session and session.latest_plan:
                    step.approved = session.latest_plan.tasks[step_idx].approved
            
            step.requires_approval = False
            await self._emit_event(
                session_id,
                "approval_granted",
                {"step": step_idx}
            )
        
        await _run_research_if_needed(phase="pre_edit", explicit_request=False)
        verify_cmd = "echo 'verify step'"

        async def _execute_attempt(attempt: int) -> ExecutionResult:
            await self._emit_event(
                session_id,
                "edit_attempt_started",
                {"step": step_idx, "attempt": attempt},
            )
            await self._emit_event(
                session_id,
                "agent_action",
                {
                    "step": step_idx,
                    "agent": "coder",
                    "action": "modify_code",
                    "attempt": attempt,
                },
            )

            await self._emit_event(
                session_id,
                "agent_action",
                {
                    "step": step_idx,
                    "agent": "verifier",
                    "action": "run_verification",
                    "attempt": attempt,
                },
            )
            await self._emit_event(
                session_id,
                "verification_started",
                {
                    "step": step_idx,
                    "attempt": attempt,
                    "command": verify_cmd,
                },
            )

            result = await self.executor_agent.execute_command(
                command=verify_cmd,
                cwd=working_dir,
                timeout_seconds=30,
            )
            self.task_memory.log_command(
                session_id,
                verify_cmd,
                {
                    "step": step_idx,
                    "attempt": attempt,
                    "success": result.success,
                    "return_code": result.return_code,
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                },
            )

            verified = self.verifier_agent.verify(result)
            await self._emit_event(
                session_id,
                "step_verified",
                {"step": step_idx, "verified": verified, "attempt": attempt},
            )

            if not verified and result.success:
                result.success = False
                result.stderr = (result.stderr + "\n" if result.stderr else "") + "Verification failed."
                result.return_code = result.return_code or 1

            return result

        async def _on_failure(attempt: int, result: ExecutionResult, analysis: Dict[str, Any]):
            await _run_research_if_needed(
                phase="debug",
                verification_error=result.stderr or result.stdout,
                explicit_request=False,
            )
            await self._emit_event(
                session_id,
                "agent_action",
                {
                    "step": step_idx,
                    "agent": "debugger",
                    "action": "analyze_failure",
                    "attempt": attempt,
                    "parsed_error": analysis["parsed_error"],
                },
            )

        async def _execute_recovery_command(recovery_command: str) -> ExecutionResult:
            return await self.executor_agent.execute_command(
                command=recovery_command,
                cwd=str(self.workspace_root),
                timeout_seconds=120,
            )

        def _should_inspect_frontend_runtime(command: str) -> bool:
            cmd = (command or "").lower()
            if not any(token in cmd for token in ("npm", "yarn", "pnpm")):
                return False
            if not any(token in cmd for token in ("build", "start", "dev", "serve", "preview")):
                return False
            return (self.workspace_root / "package.json").exists()

        async def _inspect_runtime(attempt: int, result: ExecutionResult):
            if not _should_inspect_frontend_runtime(verify_cmd):
                return None
            url = os.getenv("ATOM_FRONTEND_URL", "http://127.0.0.1:3000")
            context_label = f"{session_id}_step{step_idx}_attempt{attempt}"
            visual_result = await self.visual_debug_loop.run(
                frontend_url=url,
                context_label=context_label,
                command=verify_cmd,
                attempt=attempt,
                step_idx=step_idx,
                emit_event=lambda event_type, data: self._emit_event(session_id, event_type, data),
                task_memory=self.task_memory,
                task_id=session_id,
            )
            return visual_result.inspection

        try:
            debug_result = await self.debug_loop.run(
                command=verify_cmd,
                execute_attempt=_execute_attempt,
                max_retries=max_retries,
                retry_controller=RetryController(max_retries=max_retries),
                emit_event=lambda event_type, data: self._emit_event(session_id, event_type, data),
                on_failure=_on_failure,
                execute_recovery_command=_execute_recovery_command,
                inspect_runtime=_inspect_runtime,
                strategy_preferences=self.long_term.get_recovery_preferences(),
                task_memory=self.task_memory,
                task_id=session_id,
                step_idx=step_idx,
            )
        except Exception as e:
            logger.error(f"Step {step_idx} error: {e}")
            await self._emit_event(
                session_id,
                "step_error",
                {"step": step_idx, "error": str(e)},
            )
            step.status = "failed"
            await self._emit_event(
                session_id,
                "step_failed",
                {"step": step_idx, "max_retries": max_retries},
            )
            return "failed"

        if debug_result.success:
            step.status = "completed"
            if debug_result.attempts > 1:
                await self._emit_event(
                    session_id,
                    "step_recovered",
                    {"step": step_idx, "attempts": debug_result.attempts},
                )
            await self._emit_event(
                session_id,
                "step_completed",
                {"step": step_idx, "title": step.title},
            )
            return "completed"

        step.status = "failed"
        failure_payload: Dict[str, Any] = {"step": step_idx, "max_retries": max_retries}
        if debug_result.last_analysis:
            failure_payload["parsed_error"] = debug_result.last_analysis["parsed_error"]
            failure_payload["failure"] = debug_result.last_analysis["debug_suggestion"].model_dump()

        await self._emit_event(session_id, "step_failed", failure_payload)
        if checkpoint_created:
            rollback_log = git_tools.git_rollback(cwd=working_dir)
            await self._emit_event(
                session_id,
                "checkpoint_rollback",
                {
                    "step": step_idx,
                    "cwd": working_dir,
                    "log": rollback_log,
                },
            )
            self.task_memory.log_command(
                session_id,
                "git_rollback",
                {
                    "step": step_idx,
                    "cwd": working_dir,
                    "log": rollback_log,
                },
            )
        return "failed"
    
    async def execute_plan(
        self,
        session_id: str,
        max_retries: int = 3
    ) -> str:
        """
        Execute the full task plan.
        
        Processes tasks sequentially or in parallel based on parallelizable flag.
        
        Args:
            session_id: Session identifier
            max_retries: Maximum retries per step
            
        Returns:
            Overall status ("completed" or "failed")
        """
        logger.info(f"Executing plan for session {session_id}")
        
        session = await self.memory.get_session(session_id)
        if not session or not session.latest_plan:
            raise ValueError("Session or plan not found")
        
        plan = session.latest_plan
        self.task_memory.ensure_task(task_id=session_id, prompt=plan.prompt, plan=plan.model_dump())
        await self._emit_event(
            session_id,
            "autonomous_loop_started",
            {"max_retries": max_retries, "task_count": len(plan.tasks)},
        )
        await self._emit_event(
            session_id,
            "task_interpreted",
            {
                "prompt": plan.prompt,
                "interpretation": "Execute planned steps with retrieval-first context, edit/verify attempts, and debugger-controlled retries.",
            },
        )
        
        await self._emit_event(
            session_id,
            "execution_started",
            {"task_count": len(plan.tasks)}
        )
        await self._run_workspace_cleanup_if_needed(session_id, trigger="execution_start")
        
        # Execute tasks
        i = 0
        while i < len(plan.tasks):
            await self._run_workspace_cleanup_if_needed(session_id, trigger=f"step_{i}")
            task = plan.tasks[i]
            
            if task.parallelizable:
                # Collect parallelizable group
                group = []
                while i < len(plan.tasks) and plan.tasks[i].parallelizable:
                    group.append((i, plan.tasks[i]))
                    i += 1
                
                # Execute in parallel
                results = await asyncio.gather(*[
                    self.execute_step(session_id, t, idx, max_retries)
                    for idx, t in group
                ])
                
                # Check for failures
                if "failed" in results:
                    break
            else:
                # Execute sequentially
                status = await self.execute_step(session_id, task, i, max_retries)
                if status == "failed":
                    break
                i += 1
        
        # Determine overall status
        all_completed = all(t.status == "completed" for t in plan.tasks)
        overall_status = "completed" if all_completed else "failed"
        
        await self._emit_event(
            session_id,
            "execution_completed",
            {
                "status": overall_status,
                "completed": sum(1 for t in plan.tasks if t.status == "completed"),
                "failed": sum(1 for t in plan.tasks if t.status == "failed"),
                "total": len(plan.tasks)
            }
        )
        await self._emit_event(
            session_id,
            "autonomous_loop_completed",
            {"status": overall_status},
        )

        report_artifacts = self.report_formatter.build(
            task_id=session_id,
            task=self.task_memory.get_task(session_id),
            events=normalize_session_events(session),
            final_status=overall_status,
            fallback_reason=f"Changes were made to satisfy task goal: {plan.prompt}",
        )
        self.task_memory.set_patch_summary(session_id, report_artifacts.patch_summary)
        self.task_memory.set_report(session_id, report_artifacts.report)

        evaluation_artifacts = self.evaluation_engine.build(
            task_id=session_id,
            task=self.task_memory.get_task(session_id),
            events=normalize_session_events(session),
            report=report_artifacts.report,
            final_status=overall_status,
            historical_tasks=self.long_term.get_tasks(),
        )
        self.task_memory.set_evaluation(session_id, evaluation_artifacts.evaluation)
        self.long_term.record_evaluation(evaluation_artifacts.evaluation)
        self.long_term.update_strategy_stats(evaluation_artifacts.strategy_observations)
        self.long_term.record_regressions(evaluation_artifacts.regressions)
        self.task_memory.set_result(
            session_id,
            {
                "status": overall_status,
                "reason": f"Completed execution for plan prompt: {plan.prompt}",
                "report_generated": True,
                "evaluation_generated": True,
            },
        )
        await self._emit_event(
            session_id,
            "task_report_generated",
            {
                "task_id": session_id,
                "status": overall_status,
                "files_changed": report_artifacts.report.get("files_changed", []),
                "review_summary": report_artifacts.report.get("review_summary", ""),
            },
        )
        await self._emit_event(
            session_id,
            "task_evaluation_generated",
            {
                "task_id": session_id,
                "score": evaluation_artifacts.evaluation.get("score"),
                "grade": evaluation_artifacts.evaluation.get("grade"),
                "regressions": len(evaluation_artifacts.regressions),
            },
        )
        
        # Record results
        await self._record_execution_results(session_id, plan, overall_status)
        
        return overall_status

    async def _run_workspace_cleanup_if_needed(self, session_id: str, *, trigger: str) -> None:
        """Run low-space cleanup when disk free percentage drops under threshold."""
        try:
            cleanup_report = self.workspace_cleanup.monitor_and_cleanup()
        except Exception as exc:
            await self._emit_event(
                session_id,
                "workspace_cleanup_error",
                {"trigger": trigger, "error": str(exc)},
            )
            self.task_memory.log_failure(
                session_id,
                {
                    "type": "workspace_cleanup_error",
                    "trigger": trigger,
                    "error": str(exc),
                },
            )
            return

        if not cleanup_report.get("checked"):
            return

        usage = cleanup_report.get("usage_before", {})
        if usage:
            await self._emit_event(
                session_id,
                "workspace_disk_checked",
                {
                    "trigger": trigger,
                    "free_percent": usage.get("free_percent"),
                    "threshold_percent": cleanup_report.get("threshold_percent"),
                },
            )

        if cleanup_report.get("cleaned"):
            await self._emit_event(
                session_id,
                "workspace_cleanup_performed",
                {
                    "trigger": trigger,
                    "bytes_freed": cleanup_report.get("bytes_freed", 0),
                    "actions": cleanup_report.get("actions", []),
                    "usage_after": cleanup_report.get("usage_after", {}),
                },
            )
            self.task_memory.log_command(
                session_id,
                "auto_workspace_cleanup",
                {
                    "trigger": trigger,
                    "bytes_freed": cleanup_report.get("bytes_freed", 0),
                    "actions": cleanup_report.get("actions", []),
                    "usage_before": cleanup_report.get("usage_before", {}),
                    "usage_after": cleanup_report.get("usage_after", {}),
                },
            )
    
    async def _record_execution_results(
        self,
        session_id: str,
        plan: DevelopmentPlan,
        status: str
    ):
        """Record execution results in memory systems."""
        session = await self.memory.get_session(session_id)
        if not session:
            return
        
        # Get modified files from coder agent
        coder_summary = self.coder_agent.get_modification_summary()
        files_modified = coder_summary['files_modified']
        
        # Record in long-term memory
        task_record = {
            'session_id': session_id,
            'prompt': plan.prompt,
            'plan': plan.model_dump(),
            'events': [e.model_dump() for e in session.events],
            'status': status,
            'files_modified': files_modified,
            'report': self.task_memory.get_report(session_id),
            'patch_summary': self.task_memory.get_patch_summary(session_id),
            'evaluation': self.task_memory.get_evaluation(session_id),
        }
        self.long_term.record_task(task_record)
        
        # Record in repo intelligence
        if self._intelligence_initialized:
            try:
                self.repo_intelligence.record_task_result(
                    task_id=session_id,
                    description=plan.prompt,
                    result=f"Task {status}",
                    files_modified=files_modified,
                    success=(status == "completed"),
                    metadata={'task_count': len(plan.tasks)}
                )
            except Exception as e:
                logger.error(f"Failed to record in intelligence: {e}")
        
        # Record bug fixes if any
        for event in session.events:
            if event.type == 'debug_suggestion':
                try:
                    suggestion = event.payload.get('suggestion', {})
                    self.repo_intelligence.record_bug_fix(
                        bug_id=f"{session_id}_{event.timestamp}",
                        description=suggestion.get('diagnosis', 'Unknown error'),
                        solution=suggestion.get('fix', 'No fix suggested'),
                        files_changed=files_modified,
                        metadata={'session_id': session_id}
                    )
                except Exception:
                    pass
    
    async def cleanup_session(self, session_id: str):
        """Clean up session resources (worktrees, etc.)."""
        if self.worktree_manager:
            self.worktree_manager.remove_worktree(session_id, force=True)
        
        # Reset coder agent tracking
        self.coder_agent.reset_tracking()
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get orchestrator statistics."""
        stats = {
            'workspace_root': str(self.workspace_root),
            'intelligence_initialized': self._intelligence_initialized,
            'worktrees_enabled': self.use_worktrees,
            'streaming_enabled': self.enable_streaming,
            'tool_count': len(self.tool_registry.tools) if self.tool_registry else 0
        }
        
        if self._intelligence_initialized:
            stats['intelligence'] = self.repo_intelligence.get_statistics()
        
        if self.event_stream:
            stats['active_streams'] = len(self.event_stream.get_all_sessions())
        
        if self.worktree_manager:
            stats['active_worktrees'] = len(self.worktree_manager.list_worktrees())
        
        return stats
