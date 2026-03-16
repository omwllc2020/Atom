from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from backend.tools.browser_inspector import BrowserInspector


@dataclass
class VisualDebugResult:
    success: bool
    has_failures: bool
    inspection: Dict[str, Any]


class VisualDebugLoop:
    """Runs browser-level diagnostics after successful verification commands."""

    def __init__(self, browser_inspector: BrowserInspector):
        self.browser_inspector = browser_inspector

    async def run(
        self,
        *,
        frontend_url: str,
        context_label: str,
        command: str,
        attempt: int,
        step_idx: Optional[int],
        emit_event=None,
        task_memory=None,
        task_id: Optional[str] = None,
    ) -> VisualDebugResult:
        inspection = await self.browser_inspector.inspect(
            url=frontend_url,
            context_label=context_label,
        )

        payload = {
            "step": step_idx,
            "attempt": attempt,
            "command": command,
            "inspection": inspection,
        }

        if emit_event is not None:
            await emit_event("visual_debug_completed", payload)

        if task_memory is not None and task_id:
            task_memory.log_command(
                task_id,
                "visual_debug",
                payload,
            )

        return VisualDebugResult(
            success=bool(inspection.get("success", False)),
            has_failures=bool(inspection.get("has_failures", False)),
            inspection=inspection,
        )
