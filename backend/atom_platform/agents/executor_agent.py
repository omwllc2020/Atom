from atom_platform.models import DevelopmentPlan, ExecutionResult
from atom_platform.tools.terminal_tool import TerminalTool


class ExecutorAgent:
    """Executes plan steps through the terminal tool."""

    def __init__(self, terminal_tool: TerminalTool):
        self.terminal_tool = terminal_tool

    async def execute_command(self, command: str, cwd: str, timeout_seconds: int = 30) -> ExecutionResult:
        return await self.terminal_tool.run(command=command, cwd=cwd, timeout_seconds=timeout_seconds)

    async def execute_step(self, plan: DevelopmentPlan, step_index: int, cwd: str) -> ExecutionResult:
        if step_index < 0 or step_index >= len(plan.tasks):
            return ExecutionResult(
                success=False,
                command="",
                cwd=cwd,
                stderr=f"Step index {step_index} is out of range.",
                return_code=1,
            )

        task = plan.tasks[step_index]
        task.status = "in_progress"

        command = "echo 'No execution command set for this step yet.'"
        if "validate" in task.title.lower():
            command = "echo 'Validation placeholder: add test command here.'"
        elif "scaffold" in task.title.lower():
            command = "echo 'Scaffold placeholder: add codegen command here.'"

        result = await self.terminal_tool.run(command=command, cwd=cwd, timeout_seconds=30)
        task.status = "completed" if result.success else "failed"
        return result

