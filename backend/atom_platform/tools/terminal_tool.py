import asyncio
import time

from atom_platform.models import ExecutionResult


class TerminalTool:
    """Async terminal execution wrapper."""

    async def run(self, command: str, cwd: str, timeout_seconds: int = 30) -> ExecutionResult:
        start = time.perf_counter()
        try:
            process = await asyncio.create_subprocess_shell(
                command,
                cwd=cwd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout_seconds,
            )
            duration = time.perf_counter() - start
            stdout = stdout_bytes.decode("utf-8", errors="replace")
            stderr = stderr_bytes.decode("utf-8", errors="replace")
            return_code = process.returncode or 0
            return ExecutionResult(
                success=return_code == 0,
                command=command,
                cwd=cwd,
                stdout=stdout,
                stderr=stderr,
                return_code=return_code,
                duration_seconds=duration,
            )
        except asyncio.TimeoutError:
            duration = time.perf_counter() - start
            return ExecutionResult(
                success=False,
                command=command,
                cwd=cwd,
                stderr=f"Command timed out after {timeout_seconds} seconds.",
                return_code=124,
                duration_seconds=duration,
            )

