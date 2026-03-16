import asyncio

from backend.orchestrator.visual_debug_loop import VisualDebugLoop


class _InspectorStub:
    async def inspect(self, **kwargs):
        return {
            "success": True,
            "has_failures": True,
            "summary": "Page rendered a likely blank-screen state (very low visible DOM text).",
            "blank_screen_detected": True,
            "console_errors": [],
            "network_failures": [],
            "page_errors": [],
            "screenshot_path": "/tmp/screenshot.png",
            "diagnostics_path": "/tmp/diagnostics.json",
        }


class _TaskMemoryStub:
    def __init__(self):
        self.commands = []

    def log_command(self, task_id, command, output):
        self.commands.append({"task_id": task_id, "command": command, "output": output})


def test_visual_debug_loop_emits_event_and_logs_command():
    events = []
    memory = _TaskMemoryStub()
    loop = VisualDebugLoop(browser_inspector=_InspectorStub())

    async def emit_event(event_type, payload):
        events.append({"type": event_type, "payload": payload})

    async def run_case():
        return await loop.run(
            frontend_url="http://127.0.0.1:3000",
            context_label="session_step0_attempt0",
            command="npm run build",
            attempt=0,
            step_idx=0,
            emit_event=emit_event,
            task_memory=memory,
            task_id="task-visual-1",
        )

    result = asyncio.run(run_case())

    assert result.success is True
    assert result.has_failures is True
    assert result.inspection["blank_screen_detected"] is True
    assert any(event["type"] == "visual_debug_completed" for event in events)
    assert any(cmd["command"] == "visual_debug" for cmd in memory.commands)
