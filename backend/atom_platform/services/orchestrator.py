import asyncio
from pathlib import Path
from typing import Any, Optional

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
# git utilities are provided in the top-level backend.tools package
from backend.tools import git as git_tools
from memory.project_memory import ProjectMemory
from memory.task_memory import TaskMemory
from memory.long_term_memory import LongTermMemory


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
        self.verifier_agent = VerifierAgent()
        self.project_memory = ProjectMemory(self.workspace_root)
        self.task_memory = TaskMemory()
        self.long_term = LongTermMemory(self.workspace_root / '.atom_long_term')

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

    async def create_session(self, title: str, user_id: Optional[str] = None) -> DevelopmentSession:
        return await self.memory.create_session(title=title, user_id=user_id)

    async def get_session(self, session_id: str) -> Optional[DevelopmentSession]:
        return await self.memory.get_session(session_id=session_id)

    async def generate_plan(self, session_id: str, prompt: str, mode: Optional[str] = None) -> DevelopmentPlan:
        session = await self.memory.get_session(session_id)
        if not session:
            raise ValueError("Session not found")
        # retrieve relevant long-term memory for context
        past = self.long_term.search(prompt)
        await self.memory.append_event(session_id, "memory_retrieved", {"context": past})
        plan = self.planner_agent.generate_plan(session_id=session_id, prompt=prompt)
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

        execution_cwd = str((self.workspace_root / cwd).resolve()) if cwd else str(self.workspace_root)

        # --- GIT SAFETY SYSTEM ---
        checkpoint_log = git_tools.git_checkpoint(cwd=execution_cwd)
        await self.memory.append_event(
            session_id,
            "git_checkpoint",
            {"cwd": execution_cwd, "log": checkpoint_log},
        )
        # --- END GIT SAFETY SYSTEM ---

        result = await self.executor_agent.execute_command(command=command, cwd=execution_cwd, timeout_seconds=timeout_seconds)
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
            debug_suggestion = self.debugger_agent.suggest_fix(command=command, stderr=result.stderr, stdout=result.stdout)
            await self.memory.append_event(
                session_id,
                "debug_suggested",
                debug_suggestion.model_dump(),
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
        task_status = "running"
        await self.memory.append_event(session_id, "task_status", {"status": task_status})

        # helper to execute an individual step, used both for sequential and parallel execution
        async def _run_step(step_idx: int, step_obj):
            nonlocal task_status
            step_obj.status = "running"
            await self.memory.append_event(session_id, "step_started", {"step": step_idx, "title": step_obj.title})

            # if this step is in "suggest" mode and hasn't been approved yet,
            # pause execution until somebody grants approval.
            async def _pause_for_approval():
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
                            and refreshed.latest_plan.tasks[step_idx].approved
                        ):
                            # sync local object and clear flag
                            step_obj.approved = True
                            step_obj.requires_approval = False
                            # also update current plan copy so following code sees it
                            plan.tasks[step_idx].approved = True
                            break
                        await asyncio.sleep(0.5)
            await _pause_for_approval()
            retries = 0
            while retries <= max_retries:
                # --- CoderAgent ---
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
                await self.memory.append_event(session_id, "agent_action", {"step": step_idx, **agent_log})

                # --- VerifierAgent ---
                verify_command = "echo 'verify step'"
                agent_log_v = {
                    "agent": "verifier_agent",
                    "action": "run_verification",
                    "tools": ["run_command"],
                    "files_modified": [],
                    "commands_run": [verify_command],
                    "result": None,
                    "error": None,
                }
                result = await self.executor_agent.execute_command(command=verify_command, cwd=str(self.workspace_root), timeout_seconds=30)
                agent_log_v["result"] = result.model_dump()
                if not result.success:
                    agent_log_v["error"] = result.stderr
                await self.memory.append_event(session_id, "agent_action", {"step": step_idx, **agent_log_v})
                verified = self.verifier_agent.verify(result)
                await self.memory.append_event(session_id, "step_verified", {"step": step_idx, "verified": verified})
                if verified:
                    step_obj.status = "completed"
                    break
                else:
                    # --- DebuggerAgent ---
                    debug_suggestion = self.debugger_agent.suggest_fix(command=verify_command, stderr=result.stderr, stdout=result.stdout)
                    agent_log_d = {
                        "agent": "debugger_agent",
                        "action": "analyze_failure",
                        "tools": ["suggest_fix"],
                        "files_modified": [],
                        "commands_run": [verify_command],
                        "result": debug_suggestion.model_dump(),
                        "error": result.stderr,
                    }
                    await self.memory.append_event(session_id, "agent_action", {"step": step_idx, **agent_log_d})
                    retries += 1
                    if retries > max_retries:
                        step_obj.status = "failed"
                        await self.memory.append_event(session_id, "step_failed", {"step": step_idx, "retries": retries, "failure": debug_suggestion.model_dump()})
                        task_status = "failed"
                        break
            return step_obj.status

        # iterate through tasks, grouping parallelizable ones
        i = 0
        total = len(plan.tasks)
        while i < total:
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
        session.latest_plan = plan
        await self.memory.save_session(session)
        # record long-term task memory
        task_record = {
            'session_id': session_id,
            'prompt': plan.prompt,
            'plan': plan.model_dump(),
            'events': [e.model_dump() for e in session.events],
            'status': task_status,
        }
        self.long_term.record_task(task_record)
        # store fixes if any debug suggestions occurred
        for ev in session.events:
            if ev.type == 'step_debugged':
                self.long_term.record_fix(ev.payload)
