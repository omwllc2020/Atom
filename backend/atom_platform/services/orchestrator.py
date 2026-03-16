import asyncio
from pathlib import Path
from typing import Any, Dict, Optional
import os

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
)
from atom_platform.tools.filesystem_tool import FilesystemTool
from atom_platform.tools.terminal_tool import TerminalTool
from atom_platform.tools.browser_tool import BrowserInspector
# git utilities are provided in the top-level backend.tools package
from backend.tools import git as git_tools
from backend.tools.process_runner import ProcessRunner
from backend.tools.worktree import TaskWorktreeManager
from backend.tools.research_manager import ResearchManager
from backend.orchestrator.debug_loop import DebugLoop
from backend.orchestrator.retry_controller import RetryController
from backend.orchestrator.visual_debug_loop import VisualDebugLoop
from backend.orchestrator.reporting import TaskReportFormatter, normalize_session_events
from backend.orchestrator.evaluation import TaskEvaluationEngine
from atom_platform.services.project_planning import ProjectPlanningService
from atom_platform.services.workspace_cleanup import WorkspaceDiskCleanup
from memory.project_memory import ProjectMemory
from memory.task_memory import TaskMemory
from memory.long_term_memory import LongTermMemory
from memory.roadmap_memory import RoadmapMemory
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

    def format_context_for_planner(self, task_description: str, max_files: int = 5):
        return ""

    def record_task_result(self, **kwargs):
        return None

    def record_bug_fix(self, **kwargs):
        return None


class AtomDevelopmentOrchestrator:
    """Coordinates planner, coder, debugger, verifier, tools, and memory."""

    def __init__(self, workspace_root: Path):
        self.workspace_root = Path(workspace_root).resolve()
        self.filesystem_tool = FilesystemTool(self.workspace_root)
        self.terminal_tool = TerminalTool()
        self.memory = SessionMemory()
        self.planner_agent = PlannerAgent()
        self.executor_agent = ExecutorAgent(self.terminal_tool)
        self.debugger_agent = DebuggerAgent()
        self.debug_loop = DebugLoop(self.debugger_agent)
        self.verifier_agent = VerifierAgent()
        self.process_runner = ProcessRunner()
        self.browser_inspector = BrowserInspector(self.workspace_root / 'dev_workspace' / 'media')
        self.visual_debug_loop = VisualDebugLoop(self.browser_inspector)
        self.report_formatter = TaskReportFormatter()
        self.evaluation_engine = TaskEvaluationEngine()
        self.project_memory = ProjectMemory(self.workspace_root)
        self.task_memory = TaskMemory()
        self.long_term = LongTermMemory(self.workspace_root / '.atom_long_term')
        self.roadmap_memory = RoadmapMemory(self.workspace_root / '.atom_long_term')
        self.project_planning = ProjectPlanningService(self.roadmap_memory)
        self.workspace_cleanup = WorkspaceDiskCleanup(self.workspace_root)
        self.research_manager = ResearchManager()
        
        # Initialize worktree manager for isolated task execution
        self.worktree_manager = TaskWorktreeManager(self.workspace_root)
        
        # Initialize repo intelligence system
        api_key = os.getenv('EMERGENT_LLM_KEY')
        intelligence_cls = RepoIntelligence or _NoopRepoIntelligence
        self.repo_intelligence = intelligence_cls(repo_root=self.workspace_root, api_key=api_key)
        self._intelligence_initialized = False

    def index_repository(self):
        summary = self.project_memory.index_repository()
        # store repo pattern for long-term memory
        patterns = {
            'frontend': summary.get('frontend_entrypoints'),
            'backend': summary.get('backend_entrypoints'),
            'configs': summary.get('config_files'),
            'dependencies': summary.get('dependencies'),
        }
        self.long_term.record_repo_pattern(patterns)
        return summary
    
    async def initialize_repo_intelligence(self, force_rebuild: bool = False):
        """Initialize the repository intelligence system."""
        result = await self.repo_intelligence.initialize(force_rebuild=force_rebuild)
        self._intelligence_initialized = result.get('success', False)
        return result
    
    def get_intelligence_stats(self):
        """Get statistics about the repo intelligence system."""
        return self.repo_intelligence.get_statistics()

    def get_project_summary(self):
        return self.project_memory.get_summary()

    def log_task(self, task_id: str, prompt: str, plan: Any):
        return self.task_memory.create_task(prompt, plan)

    def log_file_touched(self, task_id: str, file_path: str):
        self.task_memory.log_file_touched(task_id, file_path)

    def log_command(self, task_id: str, command: str, output: Any):
        self.task_memory.log_command(task_id, command, output)

    def log_failure(self, task_id: str, failure: Any):
        self.task_memory.log_failure(task_id, failure)

    def set_task_result(self, task_id: str, result: Any):
        self.task_memory.set_result(task_id, result)

    def get_task_history(self):
        return self.task_memory.get_all_tasks()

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

    def plan_project(self, goal: str) -> Dict[str, Any]:
        return self.project_planning.create_project_plan(goal)

    def list_projects(self) -> Dict[str, Any]:
        return {"projects": self.project_planning.list_projects()}

    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        return self.project_planning.get_project(project_id)

    def get_project_milestones(self, project_id: str) -> Optional[Dict[str, Any]]:
        milestones = self.project_planning.get_milestones(project_id)
        if milestones is None:
            return None
        return {"milestones": milestones}

    async def execute_project_milestone(self, project_id: str, milestone_id: str, max_retries: int = 3) -> Dict[str, Any]:
        project = self.project_planning.get_project(project_id)
        if not project:
            raise ValueError("Project not found")

        session = await self.create_session(
            title=f"{project.get('goal', 'Project')} :: {milestone_id}",
            user_id=None,
            use_worktree=False,
        )

        prep = self.project_planning.begin_milestone_execution(
            project_id=project_id,
            milestone_id=milestone_id,
            session_id=session.id,
        )

        milestone = prep["milestone"]
        if prep["blocked"]:
            return {
                "project_id": project_id,
                "milestone_id": milestone_id,
                "status": "blocked",
                "blocked_by": prep.get("blocked_by", []),
                "session_id": session.id,
            }

        prompt = self.project_planning.build_milestone_prompt(
            prep["project"],
            milestone,
            prep.get("ordered_tasks", []),
        )
        await self.generate_plan(session_id=session.id, prompt=prompt, mode="safe-auto")
        await self.execute_task_plan(session.id, max_retries=max_retries)

        task_record = self.task_memory.get_task(session.id)
        task_result = task_record.get("result") if isinstance(task_record, dict) else {}
        success = isinstance(task_result, dict) and task_result.get("status") == "completed"

        project_after = self.project_planning.complete_milestone_execution(
            project_id=project_id,
            milestone_id=milestone_id,
            success=success,
            session_id=session.id,
        )

        return {
            "project_id": project_id,
            "milestone_id": milestone_id,
            "session_id": session.id,
            "status": "completed" if success else "blocked",
            "task_result": task_result,
            "project": project_after,
        }

    async def create_session(self, title: str, user_id: Optional[str] = None, use_worktree: bool = False) -> DevelopmentSession:
        """
        Create a new development session.
        
        Args:
            title: Session title
            user_id: Optional user identifier
            use_worktree: If True, create an isolated git worktree for this session
            
        Returns:
            Created DevelopmentSession
        """
        session = await self.memory.create_session(title=title, user_id=user_id)
        self.task_memory.ensure_task(task_id=session.id, prompt=title)
        
        # Create worktree if requested
        if use_worktree:
            result = self.worktree_manager.create_worktree(
                task_id=session.id,
                branch_name=None,  # Auto-generate
                base_branch='HEAD'
            )
            
            if result['success']:
                session.worktree_enabled = True
                session.worktree_path = result['worktree_path']
                session.worktree_branch = result['branch_name']
                session.worktree_status = 'active'
                await self.memory.append_event(
                    session.id,
                    "worktree_created",
                    {
                        "path": session.worktree_path,
                        "branch": session.worktree_branch
                    }
                )
            else:
                # Log error but continue without worktree
                await self.memory.append_event(
                    session.id,
                    "worktree_creation_failed",
                    {"error": result.get('error', 'Unknown error')}
                )
        
        await self.memory.save_session(session)
        return session
    
    def _get_working_directory(self, session: DevelopmentSession) -> Path:
        """
        Get the effective working directory for a session.
        
        Args:
            session: Development session
            
        Returns:
            Path to use for operations (worktree or main workspace)
        """
        if session.worktree_enabled and session.worktree_path:
            return Path(session.worktree_path)
        return self.workspace_root

    def _should_inspect_frontend_runtime(self, command: str, working_dir: Path) -> bool:
        cmd = (command or "").lower()
        if not any(token in cmd for token in ("npm", "yarn", "pnpm")):
            return False
        if not any(token in cmd for token in ("build", "start", "dev", "serve", "preview")):
            return False
        return (working_dir / "package.json").exists()
    
    async def commit_worktree_changes(self, session_id: str, message: str) -> Dict[str, Any]:
        """
        Commit changes in a session's worktree.
        
        Args:
            session_id: Session identifier
            message: Commit message
            
        Returns:
            Dictionary with commit result
        """
        session = await self.memory.get_session(session_id)
        if not session:
            return {'success': False, 'error': 'Session not found'}
        
        if not session.worktree_enabled:
            return {'success': False, 'error': 'Worktree not enabled for this session'}
        
        result = self.worktree_manager.commit_changes(
            task_id=session_id,
            message=message
        )
        
        if result['success']:
            session.worktree_status = 'committed'
            await self.memory.append_event(
                session_id,
                "worktree_committed",
                {
                    "commit_hash": result.get('commit_hash'),
                    "message": message
                }
            )
            await self.memory.save_session(session)
        
        return result
    
    async def merge_worktree_to_main(
        self,
        session_id: str,
        target_branch: str = 'main',
        strategy: str = 'merge'
    ) -> Dict[str, Any]:
        """
        Merge a session's worktree branch into the main branch.
        
        Args:
            session_id: Session identifier
            target_branch: Target branch to merge into
            strategy: 'merge' or 'rebase'
            
        Returns:
            Dictionary with merge result
        """
        session = await self.memory.get_session(session_id)
        if not session:
            return {'success': False, 'error': 'Session not found'}
        
        if not session.worktree_enabled:
            return {'success': False, 'error': 'Worktree not enabled for this session'}
        
        # Commit any pending changes first
        commit_result = self.worktree_manager.commit_changes(
            task_id=session_id,
            message=f"Final commit before merge - {session.title}"
        )
        
        # Merge to target branch
        merge_result = self.worktree_manager.merge_to_branch(
            task_id=session_id,
            target_branch=target_branch,
            strategy=strategy
        )
        
        if merge_result['success']:
            session.worktree_status = 'merged'
            await self.memory.append_event(
                session_id,
                "worktree_merged",
                {
                    "target_branch": target_branch,
                    "strategy": strategy
                }
            )
            await self.memory.save_session(session)
        else:
            await self.memory.append_event(
                session_id,
                "worktree_merge_failed",
                {
                    "error": merge_result.get('error'),
                    "conflicts": merge_result.get('conflicts', [])
                }
            )
        
        return merge_result
    
    async def cleanup_worktree(self, session_id: str, force: bool = False) -> Dict[str, Any]:
        """
        Clean up a session's worktree.
        
        Args:
            session_id: Session identifier
            force: Force cleanup even with uncommitted changes
            
        Returns:
            Dictionary with cleanup result
        """
        session = await self.memory.get_session(session_id)
        if not session:
            return {'success': False, 'error': 'Session not found'}
        
        if not session.worktree_enabled:
            return {'success': True, 'message': 'No worktree to cleanup'}
        
        # Get diff before cleanup for logging
        diff = self.worktree_manager.get_diff(session_id)
        
        result = self.worktree_manager.remove_worktree(
            task_id=session_id,
            force=force
        )
        
        if result['success']:
            session.worktree_status = 'abandoned' if diff and not force else 'cleaned'
            await self.memory.append_event(
                session_id,
                "worktree_cleaned",
                {
                    "force": force,
                    "had_changes": bool(diff and diff.strip())
                }
            )
            await self.memory.save_session(session)
        
        return result

    async def get_session(self, session_id: str) -> Optional[DevelopmentSession]:
        return await self.memory.get_session(session_id=session_id)

    async def generate_plan(self, session_id: str, prompt: str, mode: Optional[str] = None) -> DevelopmentPlan:
        session = await self.memory.get_session(session_id)
        if not session:
            raise ValueError("Session not found")
        
        # Retrieve relevant context from repo intelligence if initialized
        context_str = ""
        if self._intelligence_initialized:
            try:
                context_str = self.repo_intelligence.format_context_for_planner(
                    task_description=prompt,
                    max_files=5
                )
                await self.memory.append_event(
                    session_id, 
                    "intelligence_context_retrieved", 
                    {"context_length": len(context_str)}
                )
            except Exception as e:
                # Don't fail if intelligence retrieval fails
                await self.memory.append_event(
                    session_id, 
                    "intelligence_context_error", 
                    {"error": str(e)}
                )
        
        # retrieve relevant long-term memory for context (legacy)
        past = self.long_term.search(prompt)
        await self.memory.append_event(session_id, "memory_retrieved", {"context": past})

        top_strategies = self.long_term.get_top_strategies(limit=3)
        if top_strategies:
            strategy_lines = []
            for item in top_strategies:
                label = item.get("label") or item.get("id")
                rate = float(item.get("success_rate", 0.0))
                strategy_lines.append(f"- {label} (success_rate={rate:.2f})")

            strategy_context = "\nHigh-performing strategies from evaluation memory:\n" + "\n".join(strategy_lines)
            context_str = f"{context_str}\n{strategy_context}" if context_str else strategy_context
            await self.memory.append_event(
                session_id,
                "strategy_guidance_applied",
                {"count": len(top_strategies)},
            )
        
        # Generate plan with context
        plan = self.planner_agent.generate_plan(
            session_id=session_id, 
            prompt=prompt,
            context=context_str
        )
        
        # if the caller supplied a mode, override each task’s mode
        if mode is not None:
            for t in plan.tasks:
                t.mode = mode
        session.latest_plan = plan
        await self.memory.append_event(session_id, "plan_generated", {"prompt": prompt, "task_count": len(plan.tasks)})
        await self.memory.save_session(session)
        return plan

    async def execute_command(self, session_id: str, command: str, cwd: Optional[str], timeout_seconds: int) -> tuple[ExecutionResult, Optional[DebugSuggestion]]:
        session = await self.memory.get_session(session_id)
        if not session:
            raise ValueError("Session not found")

        # Use worktree directory if enabled, otherwise use main workspace
        base_dir = self._get_working_directory(session)
        execution_cwd = str((base_dir / cwd).resolve()) if cwd else str(base_dir)

        # --- GIT SAFETY SYSTEM ---
        checkpoint_log = git_tools.git_checkpoint(cwd=execution_cwd)
        await self.memory.append_event(
            session_id,
            "git_checkpoint",
            {"cwd": execution_cwd, "log": checkpoint_log},
        )
        # --- END GIT SAFETY SYSTEM ---

        async def _emit_live_log(entry: Dict[str, str]):
            await self.memory.append_event(
                session_id,
                "command_log",
                {
                    "command": command,
                    "cwd": execution_cwd,
                    **entry,
                },
            )

        process_result = await self.process_runner.run(
            command=command,
            cwd=execution_cwd,
            timeout_seconds=timeout_seconds,
            on_log=_emit_live_log,
        )
        result = process_result.as_execution_result()
        self.task_memory.ensure_task(task_id=session_id, prompt=session.title)
        self.task_memory.log_command(
            session_id,
            command,
            {
                "success": result.success,
                "return_code": result.return_code,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "logs": process_result.logs[-100:],
            },
        )
        await self.memory.append_event(
            session_id,
            "command_executed",
            {
                "command": command,
                "cwd": execution_cwd,
                "success": result.success,
                "return_code": result.return_code,
            },
        )

        debug_suggestion = None
        if not result.success:
            # --- GIT ROLLBACK ON FAILURE ---
            rollback_log = git_tools.git_rollback(cwd=execution_cwd)
            await self.memory.append_event(
                session_id,
                "git_rollback",
                {"cwd": execution_cwd, "log": rollback_log},
            )
            # --- END GIT ROLLBACK ---
            analysis = self.debugger_agent.analyze_failure(
                command=command,
                stderr=result.stderr,
                stdout=result.stdout,
                return_code=result.return_code,
            )
            debug_suggestion = analysis["debug_suggestion"]
            await self.memory.append_event(
                session_id,
                "debug_suggested",
                {
                    **debug_suggestion.model_dump(),
                    "parsed_error": analysis["parsed_error"],
                },
            )
            self.task_memory.log_failure(
                session_id,
                {
                    "command": command,
                    "return_code": result.return_code,
                    "parsed_error": analysis["parsed_error"],
                },
            )
        else:
            # --- GIT COMMIT ON SUCCESS ---
            commit_log = git_tools.git_commit(f"Atom: executed '{command[:40]}...'", cwd=execution_cwd)
            await self.memory.append_event(
                session_id,
                "git_commit",
                {"cwd": execution_cwd, "log": commit_log},
            )
            # --- END GIT COMMIT ---

        return result, debug_suggestion

    async def execute_task_plan(self, session_id: str, max_retries: int = 3):
        session = await self.memory.get_session(session_id)
        if not session or not session.latest_plan:
            raise ValueError("Session or plan not found")
        plan = session.latest_plan
        self.task_memory.ensure_task(task_id=session_id, prompt=plan.prompt, plan=plan.model_dump())
        task_status = "running"
        await self.memory.append_event(session_id, "task_status", {"status": task_status})
        await self.memory.append_event(
            session_id,
            "autonomous_loop_started",
            {"max_retries": max_retries, "task_count": len(plan.tasks)},
        )
        await self.memory.append_event(
            session_id,
            "task_interpreted",
            {
                "prompt": plan.prompt,
                "interpretation": "Execute planned steps with retrieval-first context, edit/verify attempts, and debugger-controlled retries.",
            },
        )
        await self._run_workspace_cleanup_if_needed(session_id, trigger="execution_start")

        try:
            retrieval_context = self.long_term.search(plan.prompt)
            summary = {
                "tasks": len((retrieval_context or {}).get("tasks", [])),
                "fixes": len((retrieval_context or {}).get("fixes", [])),
                "repo_patterns": len((retrieval_context or {}).get("repo_patterns", [])),
            }
            self.task_memory.log_research(
                session_id,
                {
                    "phase": "task_context",
                    "query": plan.prompt,
                    "summary": summary,
                },
            )
            await self.memory.append_event(
                session_id,
                "retrieval_context_built",
                {"phase": "task_context", **summary},
            )
        except Exception as exc:
            await self.memory.append_event(
                session_id,
                "retrieval_context_error",
                {"phase": "task_context", "error": str(exc)},
            )

        async def _run_research_if_needed(
            *,
            phase: str,
            step_idx: int,
            step_obj,
            verification_error: str = "",
            explicit_request: bool = False,
        ):
            decision = self.research_manager.evaluate(
                prompt=plan.prompt,
                phase=phase,
                step_title=step_obj.title,
                verification_error=verification_error,
                explicit_request=explicit_request,
            )

            if not decision.should_research:
                await self.memory.append_event(
                    session_id,
                    "research_skipped",
                    {
                        "step": step_idx,
                        "phase": phase,
                        "reason": decision.reason,
                    },
                )
                return None

            query_parts = [plan.prompt, step_obj.title, step_obj.description, verification_error]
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
                self.task_memory.log_research(session_id, history)
                self.long_term.record_research(history)
                await self.memory.append_event(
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
                await self.memory.append_event(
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

        # helper to execute an individual step, used both for sequential and parallel execution
        async def _run_step(step_idx: int, step_obj):
            nonlocal task_status
            step_obj.status = "running"
            await self.memory.append_event(session_id, "step_started", {"step": step_idx, "title": step_obj.title})
            working_dir = str(self._get_working_directory(session))
            checkpoint_created = False

            if session.worktree_enabled:
                checkpoint_log = git_tools.git_checkpoint(cwd=working_dir)
                checkpoint_created = "Saved working directory" in (checkpoint_log or "")
                await self.memory.append_event(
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
                await self.memory.append_event(
                    session_id,
                    "checkpoint_skipped",
                    {
                        "step": step_idx,
                        "reason": "worktree_not_enabled",
                    },
                )

            # if this step is in "suggest" mode and hasn't been approved yet,
            # pause execution until somebody grants approval.
            async def _pause_for_approval() -> bool:
                if step_obj.mode == "suggest" and not step_obj.approved:
                    step_obj.requires_approval = True
                    await self.memory.append_event(session_id, "pending_approval", {"step": step_idx})
                    await self.memory.save_session(session)
                    # loop until the session record shows approval
                    while True:
                        refreshed = await self.memory.get_session(session_id)
                        if (
                            refreshed
                            and refreshed.latest_plan
                        ):
                            current_step = refreshed.latest_plan.tasks[step_idx]
                            if current_step.approved:
                                # sync local object and clear flag
                                step_obj.approved = True
                                step_obj.requires_approval = False
                                # also update current plan copy so following code sees it
                                plan.tasks[step_idx].approved = True
                                return True

                            # A denied step is marked failed by API handlers; stop waiting.
                            if current_step.status == "failed":
                                step_obj.requires_approval = False
                                step_obj.status = "failed"
                                plan.tasks[step_idx].requires_approval = False
                                plan.tasks[step_idx].status = "failed"
                                return False

                        await asyncio.sleep(0.5)
                return True

            approved_to_continue = await _pause_for_approval()
            if not approved_to_continue:
                task_status = "failed"
                return "failed"

            await _run_research_if_needed(
                phase="pre_edit",
                step_idx=step_idx,
                step_obj=step_obj,
                explicit_request=False,
            )
            verify_command = "echo 'verify step'"

            async def _execute_attempt(attempt: int) -> ExecutionResult:
                # --- CoderAgent ---
                await self.memory.append_event(
                    session_id,
                    "edit_attempt_started",
                    {"step": step_idx, "attempt": attempt},
                )
                agent_log = {
                    "agent": "coder_agent",
                    "action": "modify_code",
                    "tools": ["read_file", "write_file", "search_code"],
                    "files_modified": [],
                    "commands_run": [],
                    "result": None,
                    "error": None,
                }
                agent_log["files_modified"].append("example.py")
                await self.memory.append_event(
                    session_id,
                    "agent_action",
                    {"step": step_idx, "attempt": attempt, **agent_log},
                )

                # --- VerifierAgent ---
                await self.memory.append_event(
                    session_id,
                    "verification_started",
                    {"step": step_idx, "attempt": attempt, "command": verify_command},
                )
                agent_log_v = {
                    "agent": "verifier_agent",
                    "action": "run_verification",
                    "tools": ["run_command"],
                    "files_modified": [],
                    "commands_run": [verify_command],
                    "result": None,
                    "error": None,
                }
                # Use worktree directory if enabled
                result = await self.executor_agent.execute_command(command=verify_command, cwd=working_dir, timeout_seconds=30)
                agent_log_v["result"] = result.model_dump()
                if not result.success:
                    agent_log_v["error"] = result.stderr
                self.task_memory.log_command(
                    session_id,
                    verify_command,
                    {
                        "step": step_idx,
                        "attempt": attempt,
                        "success": result.success,
                        "return_code": result.return_code,
                        "stdout": result.stdout,
                        "stderr": result.stderr,
                    },
                )
                await self.memory.append_event(
                    session_id,
                    "agent_action",
                    {"step": step_idx, "attempt": attempt, **agent_log_v},
                )
                verified = self.verifier_agent.verify(result)
                await self.memory.append_event(
                    session_id,
                    "step_verified",
                    {"step": step_idx, "verified": verified, "attempt": attempt},
                )
                if not verified and result.success:
                    result.success = False
                    result.stderr = (result.stderr + "\n" if result.stderr else "") + "Verification failed."
                    result.return_code = result.return_code or 1
                return result

            async def _emit_event(event_type: str, payload: Dict[str, Any]):
                await self.memory.append_event(session_id, event_type, payload)

            async def _on_failure(attempt: int, result: ExecutionResult, analysis: Dict[str, Any]):
                await _run_research_if_needed(
                    phase="debug",
                    step_idx=step_idx,
                    step_obj=step_obj,
                    verification_error=result.stderr or result.stdout,
                    explicit_request=False,
                )
                await self.memory.append_event(
                    session_id,
                    "agent_action",
                    {
                        "step": step_idx,
                        "attempt": attempt,
                        "agent": "debugger_agent",
                        "action": "analyze_failure",
                        "tools": ["error_parser", "suggest_fix"],
                        "files_modified": [],
                        "commands_run": [verify_command],
                        "result": analysis["debug_suggestion"].model_dump(),
                        "error": result.stderr,
                        "parsed_error": analysis["parsed_error"],
                    },
                )

            async def _execute_recovery_command(recovery_command: str) -> ExecutionResult:
                working_dir = str(self._get_working_directory(session))
                return await self.executor_agent.execute_command(
                    command=recovery_command,
                    cwd=working_dir,
                    timeout_seconds=120,
                )

            async def _inspect_runtime(attempt: int, result: ExecutionResult):
                working_dir = self._get_working_directory(session)
                if not self._should_inspect_frontend_runtime(verify_command, working_dir):
                    return None

                url = os.getenv("ATOM_FRONTEND_URL", "http://127.0.0.1:3000")
                context_label = f"{session_id}_step{step_idx}_attempt{attempt}"
                visual_result = await self.visual_debug_loop.run(
                    frontend_url=url,
                    context_label=context_label,
                    command=verify_command,
                    attempt=attempt,
                    step_idx=step_idx,
                    emit_event=_emit_event,
                    task_memory=self.task_memory,
                    task_id=session_id,
                )
                return visual_result.inspection

            debug_result = await self.debug_loop.run(
                command=verify_command,
                execute_attempt=_execute_attempt,
                max_retries=max_retries,
                retry_controller=RetryController(max_retries=max_retries),
                emit_event=_emit_event,
                on_failure=_on_failure,
                execute_recovery_command=_execute_recovery_command,
                inspect_runtime=_inspect_runtime,
                strategy_preferences=self.long_term.get_recovery_preferences(),
                task_memory=self.task_memory,
                task_id=session_id,
                step_idx=step_idx,
            )

            if debug_result.success:
                step_obj.status = "completed"
                if debug_result.attempts > 1:
                    await self.memory.append_event(
                        session_id,
                        "step_recovered",
                        {"step": step_idx, "attempts": debug_result.attempts},
                    )
            else:
                step_obj.status = "failed"
                failure_payload: Dict[str, Any] = {
                    "step": step_idx,
                    "retries": max_retries,
                }
                if debug_result.last_analysis:
                    failure_payload["failure"] = debug_result.last_analysis["debug_suggestion"].model_dump()
                    failure_payload["parsed_error"] = debug_result.last_analysis["parsed_error"]
                await self.memory.append_event(session_id, "step_failed", failure_payload)
                if checkpoint_created:
                    rollback_log = git_tools.git_rollback(cwd=working_dir)
                    await self.memory.append_event(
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
                task_status = "failed"
            return step_obj.status

        # iterate through tasks, grouping parallelizable ones
        i = 0
        total = len(plan.tasks)
        while i < total:
            await self._run_workspace_cleanup_if_needed(session_id, trigger=f"step_{i}")
            if plan.tasks[i].parallelizable:
                # collect contiguous parallelizable steps
                group_indices = []
                while i < total and plan.tasks[i].parallelizable:
                    group_indices.append(i)
                    i += 1
                # execute them concurrently
                await asyncio.gather(*[_run_step(idx, plan.tasks[idx]) for idx in group_indices])
                # if any failed, break the outer loop
                if any(plan.tasks[idx].status == "failed" for idx in group_indices):
                    break
            else:
                await _run_step(i, plan.tasks[i])
                if plan.tasks[i].status == "failed":
                    break
                i += 1

        if all(s.status == "completed" for s in plan.tasks):
            task_status = "completed"
        await self.memory.append_event(session_id, "task_status", {"status": task_status})
        await self.memory.append_event(
            session_id,
            "autonomous_loop_completed",
            {"status": task_status},
        )
        session.latest_plan = plan
        await self.memory.save_session(session)

        report_artifacts = self.report_formatter.build(
            task_id=session_id,
            task=self.task_memory.get_task(session_id),
            events=normalize_session_events(session),
            final_status=task_status,
            fallback_reason=f"Changes were made to satisfy task goal: {plan.prompt}",
        )
        self.task_memory.set_patch_summary(session_id, report_artifacts.patch_summary)
        self.task_memory.set_report(session_id, report_artifacts.report)

        evaluation_artifacts = self.evaluation_engine.build(
            task_id=session_id,
            task=self.task_memory.get_task(session_id),
            events=normalize_session_events(session),
            report=report_artifacts.report,
            final_status=task_status,
            historical_tasks=self.long_term.get_tasks(),
        )
        self.task_memory.set_evaluation(session_id, evaluation_artifacts.evaluation)
        self.long_term.record_evaluation(evaluation_artifacts.evaluation)
        self.long_term.update_strategy_stats(evaluation_artifacts.strategy_observations)
        self.long_term.record_regressions(evaluation_artifacts.regressions)
        self.task_memory.set_result(
            session_id,
            {
                "status": task_status,
                "reason": f"Completed execution for plan prompt: {plan.prompt}",
                "report_generated": True,
                "evaluation_generated": True,
            },
        )
        await self.memory.append_event(
            session_id,
            "task_report_generated",
            {
                "task_id": session_id,
                "status": task_status,
                "files_changed": report_artifacts.report.get("files_changed", []),
                "review_summary": report_artifacts.report.get("review_summary", ""),
            },
        )
        await self.memory.append_event(
            session_id,
            "task_evaluation_generated",
            {
                "task_id": session_id,
                "score": evaluation_artifacts.evaluation.get("score"),
                "grade": evaluation_artifacts.evaluation.get("grade"),
                "regressions": len(evaluation_artifacts.regressions),
            },
        )

        # record long-term task memory
        task_record = {
            'session_id': session_id,
            'prompt': plan.prompt,
            'plan': plan.model_dump(),
            'events': [e.model_dump() for e in session.events],
            'status': task_status,
            'report': report_artifacts.report,
            'patch_summary': report_artifacts.patch_summary,
            'evaluation': evaluation_artifacts.evaluation,
        }
        self.long_term.record_task(task_record)
        
        # Record task result in repo intelligence if initialized
        if self._intelligence_initialized:
            try:
                # Collect files that were modified (from events)
                files_modified = []
                for ev in session.events:
                    if ev.type == 'agent_action' and 'files_modified' in ev.payload:
                        files_modified.extend(ev.payload['files_modified'])
                
                # Remove duplicates
                files_modified = list(set(files_modified))
                
                self.repo_intelligence.record_task_result(
                    task_id=session_id,
                    description=plan.prompt,
                    result=f"Task {task_status}",
                    files_modified=files_modified,
                    success=(task_status == "completed"),
                    metadata={'task_count': len(plan.tasks)}
                )
            except Exception as e:
                # Don't fail the task if recording fails
                await self.memory.append_event(
                    session_id,
                    "intelligence_record_error",
                    {"error": str(e)}
                )
        
        # store fixes if any debug suggestions occurred
        for ev in session.events:
            if ev.type == 'step_debugged':
                self.long_term.record_fix(ev.payload)
                
                # Also record in repo intelligence if initialized
                if self._intelligence_initialized:
                    try:
                        debug_data = ev.payload
                        self.repo_intelligence.record_bug_fix(
                            bug_id=f"{session_id}_{ev.timestamp}",
                            description=debug_data.get('error', 'Unknown error'),
                            solution=debug_data.get('suggestion', 'No suggestion'),
                            files_changed=debug_data.get('files', []),
                            metadata={'session_id': session_id}
                        )
                    except Exception:
                        pass  # Silently fail bug fix recording

    async def _run_workspace_cleanup_if_needed(self, session_id: str, *, trigger: str) -> None:
        """Run low-space cleanup when disk free percentage drops under threshold."""
        try:
            cleanup_report = self.workspace_cleanup.monitor_and_cleanup()
        except Exception as exc:
            await self.memory.append_event(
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
            await self.memory.append_event(
                session_id,
                "workspace_disk_checked",
                {
                    "trigger": trigger,
                    "free_percent": usage.get("free_percent"),
                    "threshold_percent": cleanup_report.get("threshold_percent"),
                },
            )

        if cleanup_report.get("cleaned"):
            await self.memory.append_event(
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
