from __future__ import annotations

import asyncio
import inspect
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional

from backend.tools.log_capture import LogCapture


LogCallback = Callable[[Dict[str, str]], Optional[Awaitable[None]]]


@dataclass
class ProcessRunResult:
    success: bool
    command: str
    cwd: str
    stdout: str
    stderr: str
    return_code: int
    duration_seconds: float
    logs: List[Dict[str, str]]

    def as_execution_result(self):
        # Imported lazily to avoid forcing atom_platform model import in utility-only usage.
        from atom_platform.models import ExecutionResult

        return ExecutionResult(
            success=self.success,
            command=self.command,
            cwd=self.cwd,
            stdout=self.stdout,
            stderr=self.stderr,
            return_code=self.return_code,
            duration_seconds=self.duration_seconds,
        )


class ProcessRunner:
    """Runs shell commands while streaming stdout/stderr lines to a callback."""

    async def run(
        self,
        *,
        command: str,
        cwd: str,
        timeout_seconds: int = 30,
        on_log: Optional[LogCallback] = None,
    ) -> ProcessRunResult:
        start = time.perf_counter()
        capture = LogCapture()
        resolved_cwd = str(Path(cwd).resolve())

        process = await asyncio.create_subprocess_shell(
            command,
            cwd=resolved_cwd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        stdout_lines: List[str] = []
        stderr_lines: List[str] = []

        async def _forward_stream(stream: Any, name: str, sink: List[str]):
            while True:
                line_bytes = await stream.readline()
                if not line_bytes:
                    break
                decoded = line_bytes.decode("utf-8", errors="replace").rstrip("\n")
                sink.append(decoded)
                entry = capture.add(name, decoded).to_dict()
                if on_log is not None:
                    maybe_coro = on_log(entry)
                    if inspect.isawaitable(maybe_coro):
                        await maybe_coro

        stream_tasks = [
            asyncio.create_task(_forward_stream(process.stdout, "stdout", stdout_lines)),
            asyncio.create_task(_forward_stream(process.stderr, "stderr", stderr_lines)),
        ]

        timed_out = False
        try:
            await asyncio.wait_for(process.wait(), timeout=timeout_seconds)
        except asyncio.TimeoutError:
            timed_out = True
            process.kill()
            await process.wait()
            timeout_message = f"Command timed out after {timeout_seconds} seconds."
            stderr_lines.append(timeout_message)
            capture.add("stderr", timeout_message)

        await asyncio.gather(*stream_tasks, return_exceptions=True)

        duration = time.perf_counter() - start
        return_code = process.returncode if process.returncode is not None else 1
        if timed_out and return_code == 0:
            return_code = 124

        stdout = "\n".join(stdout_lines)
        stderr = "\n".join(stderr_lines)

        return ProcessRunResult(
            success=(return_code == 0 and not timed_out),
            command=command,
            cwd=resolved_cwd,
            stdout=stdout,
            stderr=stderr,
            return_code=return_code,
            duration_seconds=duration,
            logs=capture.to_dict_list(),
        )
