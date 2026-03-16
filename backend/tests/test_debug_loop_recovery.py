import json
import sys
from pathlib import Path

# Ensure top-level backend packages (e.g. atom_platform) are importable in tests.
backend_path = Path(__file__).parent.parent
workspace_path = backend_path.parent
sys.path.insert(0, str(backend_path))
sys.path.insert(0, str(workspace_path))

from atom_platform.models import ExecutionResult
from backend.orchestrator.debug_loop import DebugLoop
from backend.orchestrator.retry_controller import RetryController


class _TaskMemoryStub:
    def __init__(self):
        self.commands = []
        self.failures = []

    def log_command(self, task_id, command, output):
        self.commands.append({"task_id": task_id, "command": command, "output": output})

    def log_failure(self, task_id, failure):
        self.failures.append({"task_id": task_id, "failure": failure})


def _result(success, command, cwd, stderr="", stdout="", return_code=0):
    return ExecutionResult(
        success=success,
        command=command,
        cwd=str(cwd),
        stderr=stderr,
        stdout=stdout,
        return_code=return_code,
        duration_seconds=0.0,
    )


async def _emit_to(events, event_type, payload):
    events.append({"type": event_type, "payload": payload})


def test_retries_npm_install_with_legacy_peer_deps_on_resolution_error(tmp_path):
    loop = DebugLoop()
    events = []
    memory = _TaskMemoryStub()
    recovery_commands = []
    attempts = {"count": 0}

    async def execute_attempt(attempt):
        attempts["count"] += 1
        if attempt == 0:
            return _result(
                success=False,
                command="npm install",
                cwd=tmp_path,
                stderr="npm ERR! ERESOLVE unable to resolve dependency tree",
                return_code=1,
            )
        return _result(success=True, command="npm install", cwd=tmp_path)

    async def execute_recovery(command):
        recovery_commands.append(command)
        return _result(success=True, command=command, cwd=tmp_path)

    async def run_case():
        return await loop.run(
            command="npm install",
            execute_attempt=execute_attempt,
            max_retries=1,
            emit_event=lambda event_type, payload: _emit_to(events, event_type, payload),
            execute_recovery_command=execute_recovery,
            task_memory=memory,
            task_id="task-1",
            step_idx=0,
        )

    import asyncio

    result = asyncio.run(run_case())

    assert result.success is True
    assert attempts["count"] == 2
    assert recovery_commands == ["npm install --legacy-peer-deps"]
    assert any(event["type"] == "debug_recovery_decision" for event in events)
    assert any(event["type"] == "debug_recovery_executed" for event in events)
    assert any(cmd["command"] == "npm install --legacy-peer-deps" for cmd in memory.commands)


def test_retries_build_after_install_when_script_command_missing(tmp_path):
    package_json = {
        "name": "frontend",
        "scripts": {"build": "craco build"},
        "dependencies": {},
    }
    (Path(tmp_path) / "package.json").write_text(json.dumps(package_json), encoding="utf-8")

    loop = DebugLoop()
    events = []
    memory = _TaskMemoryStub()
    recovery_commands = []

    async def execute_attempt(attempt):
        if attempt == 0:
            return _result(
                success=False,
                command="npm run build",
                cwd=tmp_path,
                stderr="sh: 1: craco: not found",
                return_code=127,
            )
        return _result(success=True, command="npm run build", cwd=tmp_path)

    async def execute_recovery(command):
        recovery_commands.append(command)
        return _result(success=True, command=command, cwd=tmp_path)

    async def run_case():
        return await loop.run(
            command="npm run build",
            execute_attempt=execute_attempt,
            max_retries=1,
            emit_event=lambda event_type, payload: _emit_to(events, event_type, payload),
            execute_recovery_command=execute_recovery,
            task_memory=memory,
            task_id="task-2",
            step_idx=1,
        )

    import asyncio

    result = asyncio.run(run_case())

    assert result.success is True
    assert recovery_commands == ["npm install"]
    decisions = [e for e in events if e["type"] == "debug_recovery_decision"]
    assert decisions
    assert decisions[0]["payload"]["reason"] == "script_command_not_found"
    assert decisions[0]["payload"]["missing_command"] == "craco"
    assert any(cmd["command"] == "npm install" for cmd in memory.commands)


def test_runtime_browser_failures_trigger_retry_path(tmp_path):
    loop = DebugLoop()
    events = []
    memory = _TaskMemoryStub()
    attempts = {"count": 0}

    async def execute_attempt(attempt):
        attempts["count"] += 1
        if attempt == 0:
            return _result(success=True, command="npm run build", cwd=tmp_path)
        return _result(success=True, command="npm run build", cwd=tmp_path)

    async def inspect_runtime(attempt, result):
        if attempt == 0:
            return {
                "success": True,
                "has_failures": True,
                "summary": "Runtime issues detected: 1 console errors, 0 page errors, 0 network failures.",
                "blank_screen_detected": True,
                "console_errors": [{"type": "error", "text": "Uncaught ReferenceError: React is not defined"}],
                "network_failures": [],
                "page_errors": [],
                "screenshot_path": "/tmp/runtime.png",
                "diagnostics_path": "/tmp/runtime.json",
            }
        return {
            "success": True,
            "has_failures": False,
            "summary": "Browser inspection completed.",
            "blank_screen_detected": False,
            "console_errors": [],
            "network_failures": [],
            "page_errors": [],
        }

    async def run_case():
        return await loop.run(
            command="npm run build",
            execute_attempt=execute_attempt,
            max_retries=1,
            emit_event=lambda event_type, payload: _emit_to(events, event_type, payload),
            inspect_runtime=inspect_runtime,
            task_memory=memory,
            task_id="task-3",
            step_idx=2,
        )

    import asyncio

    result = asyncio.run(run_case())

    assert result.success is True
    assert attempts["count"] == 2
    assert any(event["type"] == "browser_inspection" for event in events)
    assert any(event["type"] == "browser_runtime_failure" for event in events)
    assert any(cmd["command"] == "browser_inspection" for cmd in memory.commands)
    inspected = [event for event in events if event["type"] == "browser_inspection"]
    assert inspected[0]["payload"]["inspection"]["blank_screen_detected"] is True


def test_duplicate_failure_detection_stops_before_max_retries(tmp_path):
    loop = DebugLoop()
    events = []
    memory = _TaskMemoryStub()
    attempts = {"count": 0}

    async def execute_attempt(attempt):
        attempts["count"] += 1
        return _result(
            success=False,
            command="pytest -q",
            cwd=tmp_path,
            stderr="Traceback (most recent call last):\nValueError: same failure",
            return_code=1,
        )

    async def run_case():
        return await loop.run(
            command="pytest -q",
            execute_attempt=execute_attempt,
            max_retries=5,
            retry_controller=RetryController(max_retries=5, duplicate_failure_limit=2),
            emit_event=lambda event_type, payload: _emit_to(events, event_type, payload),
            task_memory=memory,
            task_id="task-dup",
            step_idx=4,
        )

    import asyncio

    result = asyncio.run(run_case())

    assert result.success is False
    # First failure retries once; second identical failure stops loop.
    assert attempts["count"] == 2
    stop_events = [e for e in events if e["type"] == "debug_retry_stopped"]
    assert stop_events
    assert stop_events[-1]["payload"]["reason"] == "duplicate_failure_detected"
