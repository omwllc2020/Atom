from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, Optional

from atom_platform.models import ExecutionResult
from backend.agents.debugger_agent import DebuggerAgent
from backend.orchestrator.retry_controller import RetryController


ExecuteAttempt = Callable[[int], Awaitable[ExecutionResult]]
EventEmitter = Callable[[str, Dict[str, Any]], Awaitable[None]]
FailureHook = Callable[[int, ExecutionResult, Dict[str, Any]], Awaitable[None]]
RecoveryExecutor = Callable[[str], Awaitable[ExecutionResult]]
RuntimeInspector = Callable[[int, ExecutionResult], Awaitable[Optional[Dict[str, Any]]]]


@dataclass
class DebugLoopResult:
    success: bool
    result: ExecutionResult
    attempts: int
    last_analysis: Optional[Dict[str, Any]] = None


class DebugLoop:
    """Coordinates retries, error parsing, and debug suggestion emission."""

    def __init__(self, debugger_agent: Optional[DebuggerAgent] = None):
        self.debugger_agent = debugger_agent or DebuggerAgent()

    def _is_dependency_resolution_error(self, stderr: str) -> bool:
        text = (stderr or "").lower()
        markers = [
            "eresolve",
            "unable to resolve dependency tree",
            "could not resolve dependency",
            "conflicting peer dependency",
        ]
        return any(marker in text for marker in markers)

    def _extract_missing_command(self, stderr: str) -> Optional[str]:
        text = stderr or ""
        patterns = [
            r"sh:\s*\d+:\s*([\w.-]+):\s*not found",
            r"([\w.-]+):\s*command not found",
        ]
        for pattern in patterns:
            match = re.search(pattern, text, flags=re.IGNORECASE)
            if match:
                return match.group(1)
        return None

    def _is_script_command(self, cwd: str, missing_cmd: str) -> bool:
        package_file = Path(cwd) / "package.json"
        if not package_file.exists():
            return False

        try:
            package_json = json.loads(package_file.read_text(encoding="utf-8"))
        except Exception:
            return False

        scripts = package_json.get("scripts") or {}
        if not isinstance(scripts, dict):
            return False

        token_pattern = re.compile(r"\b" + re.escape(missing_cmd) + r"\b")
        for script in scripts.values():
            if isinstance(script, str) and token_pattern.search(script):
                return True
        return False

    def _recovery_decision(
        self,
        command: str,
        result: ExecutionResult,
        strategy_preferences: Optional[Dict[str, str]] = None,
    ) -> Optional[Dict[str, str]]:
        command_lower = (command or "").strip().lower()

        if (
            (command_lower == "npm install" or command_lower.startswith("npm install ") or command_lower.startswith("npm i "))
            and "--legacy-peer-deps" not in command_lower
            and self._is_dependency_resolution_error(result.stderr)
        ):
            recovery = {
                "reason": "dependency_resolution_error",
                "recovery_command": "npm install --legacy-peer-deps",
            }
            preferred = (strategy_preferences or {}).get(recovery["reason"])
            if isinstance(preferred, str) and preferred.strip():
                recovery["recovery_command"] = preferred.strip()
                recovery["strategy_source"] = "evaluation_memory"
            return recovery

        missing_cmd = self._extract_missing_command(result.stderr)
        if missing_cmd and "build" in command_lower and self._is_script_command(result.cwd, missing_cmd):
            recovery = {
                "reason": "script_command_not_found",
                "recovery_command": "npm install",
                "missing_command": missing_cmd,
            }
            preferred = (strategy_preferences or {}).get(recovery["reason"])
            if isinstance(preferred, str) and preferred.strip():
                recovery["recovery_command"] = preferred.strip()
                recovery["strategy_source"] = "evaluation_memory"
            return recovery

        return None

    def _runtime_failure_text(self, inspection: Dict[str, Any]) -> str:
        summary = inspection.get("summary") or "Browser/runtime inspection detected failures."
        console_errors = inspection.get("console_errors") or []
        network_failures = inspection.get("network_failures") or []
        page_errors = inspection.get("page_errors") or []
        blank_screen = bool(inspection.get("blank_screen_detected"))
        screenshot_path = inspection.get("screenshot_path")
        diagnostics_path = inspection.get("diagnostics_path")

        lines = [summary]
        if console_errors:
            lines.append(f"Console errors: {len(console_errors)}")
            lines.extend(f"- {item.get('text', '')}" for item in console_errors[:3])
        if page_errors:
            lines.append(f"Page errors: {len(page_errors)}")
            lines.extend(f"- {item.get('message', '')}" for item in page_errors[:3])
        if network_failures:
            lines.append(f"Network failures: {len(network_failures)}")
            lines.extend(
                f"- {item.get('method', '')} {item.get('url', '')} ({item.get('error_text', '')})"
                for item in network_failures[:3]
            )
        if blank_screen:
            lines.append("Blank screen detected: true")
        if screenshot_path:
            lines.append(f"Screenshot: {screenshot_path}")
        if diagnostics_path:
            lines.append(f"Diagnostics: {diagnostics_path}")
        return "\n".join(line for line in lines if line)

    async def run(
        self,
        *,
        command: str,
        execute_attempt: ExecuteAttempt,
        max_retries: int,
        emit_event: EventEmitter,
        on_failure: Optional[FailureHook] = None,
        execute_recovery_command: Optional[RecoveryExecutor] = None,
        inspect_runtime: Optional[RuntimeInspector] = None,
        strategy_preferences: Optional[Dict[str, str]] = None,
        task_memory: Optional[Any] = None,
        task_id: Optional[str] = None,
        step_idx: Optional[int] = None,
        retry_controller: Optional[RetryController] = None,
    ) -> DebugLoopResult:
        last_result: Optional[ExecutionResult] = None
        last_analysis: Optional[Dict[str, Any]] = None
        controller = retry_controller or RetryController(max_retries=max_retries)

        for attempt in range(max_retries + 1):
            result = await execute_attempt(attempt)
            runtime_inspection: Optional[Dict[str, Any]] = None

            if result.success and inspect_runtime is not None:
                try:
                    runtime_inspection = await inspect_runtime(attempt, result)
                except Exception as exc:  # pragma: no cover - defensive event/reporting path
                    runtime_inspection = {
                        "success": False,
                        "has_failures": True,
                        "summary": f"Runtime inspection failed: {exc}",
                        "inspector_error": str(exc),
                        "console_errors": [],
                        "network_failures": [],
                        "page_errors": [],
                    }

                if runtime_inspection is not None:
                    await emit_event(
                        "browser_inspection",
                        {
                            "step": step_idx,
                            "attempt": attempt,
                            "command": command,
                            "inspection": runtime_inspection,
                        },
                    )

                    if task_memory is not None and task_id:
                        task_memory.log_command(
                            task_id,
                            "browser_inspection",
                            {
                                "step": step_idx,
                                "attempt": attempt,
                                "command": command,
                                "inspection": runtime_inspection,
                            },
                        )

                    if runtime_inspection.get("has_failures"):
                        runtime_stderr = self._runtime_failure_text(runtime_inspection)
                        result = ExecutionResult(
                            success=False,
                            command=result.command,
                            cwd=result.cwd,
                            stdout=result.stdout,
                            stderr=(result.stderr + "\n" if result.stderr else "") + runtime_stderr,
                            return_code=result.return_code or 1,
                            duration_seconds=result.duration_seconds,
                        )
                        await emit_event(
                            "browser_runtime_failure",
                            {
                                "step": step_idx,
                                "attempt": attempt,
                                "command": command,
                                "summary": runtime_inspection.get("summary"),
                            },
                        )

            last_result = result

            if result.success:
                return DebugLoopResult(
                    success=True,
                    result=result,
                    attempts=attempt + 1,
                    last_analysis=last_analysis,
                )

            analysis = self.debugger_agent.analyze_failure(
                command=command,
                stderr=result.stderr,
                stdout=result.stdout,
                return_code=result.return_code,
            )
            last_analysis = analysis

            payload = {
                "step": step_idx,
                "attempt": attempt,
                "command": command,
                "return_code": result.return_code,
                "parsed_error": analysis["parsed_error"],
            }
            if runtime_inspection is not None:
                payload["browser_inspection"] = runtime_inspection
            await emit_event("error_parsed", payload)
            await emit_event(
                "debug_suggestion",
                {
                    "step": step_idx,
                    "attempt": attempt,
                    "suggestion": analysis["debug_suggestion"].model_dump(),
                    "parsed_error": analysis["parsed_error"],
                    "browser_inspection": runtime_inspection,
                },
            )

            if task_memory is not None and task_id:
                task_memory.log_failure(
                    task_id,
                    {
                        "step": step_idx,
                        "attempt": attempt,
                        "command": command,
                        "return_code": result.return_code,
                        "parsed_error": analysis["parsed_error"],
                        "browser_inspection": runtime_inspection,
                    },
                )

            if on_failure is not None:
                await on_failure(attempt, result, analysis)

            retry_decision = controller.evaluate_retry(
                attempt=attempt,
                parsed_error=analysis.get("parsed_error"),
                stderr=result.stderr,
                return_code=result.return_code,
            )
            await emit_event(
                "debug_retry_decision",
                {
                    "step": step_idx,
                    "attempt": attempt,
                    **retry_decision.to_dict(),
                },
            )
            if task_memory is not None and task_id:
                task_memory.log_command(
                    task_id,
                    "retry_controller",
                    {
                        "step": step_idx,
                        "attempt": attempt,
                        **retry_decision.to_dict(),
                    },
                )

            recovery = self._recovery_decision(command, result, strategy_preferences=strategy_preferences)
            if recovery and retry_decision.should_retry:
                recovery_payload = {
                    "step": step_idx,
                    "attempt": attempt,
                    "command": command,
                    "reason": recovery["reason"],
                    "recovery_command": recovery["recovery_command"],
                }
                if "missing_command" in recovery:
                    recovery_payload["missing_command"] = recovery["missing_command"]
                if "strategy_source" in recovery:
                    recovery_payload["strategy_source"] = recovery["strategy_source"]

                await emit_event("debug_recovery_decision", recovery_payload)
                if task_memory is not None and task_id:
                    task_memory.log_command(
                        task_id,
                        recovery["recovery_command"],
                        {
                            "type": "recovery_decision",
                            **recovery_payload,
                        },
                    )

                if execute_recovery_command is not None:
                    recovery_result = await execute_recovery_command(recovery["recovery_command"])
                    await emit_event(
                        "debug_recovery_executed",
                        {
                            **recovery_payload,
                            "success": recovery_result.success,
                            "return_code": recovery_result.return_code,
                        },
                    )
                    if task_memory is not None and task_id:
                        task_memory.log_command(
                            task_id,
                            recovery["recovery_command"],
                            {
                                "type": "recovery_execution",
                                "success": recovery_result.success,
                                "return_code": recovery_result.return_code,
                                "stdout": recovery_result.stdout,
                                "stderr": recovery_result.stderr,
                            },
                        )

            if retry_decision.should_retry:
                await emit_event(
                    "debug_retry_scheduled",
                    {"step": step_idx, "next_attempt": attempt + 1, "max_retries": max_retries},
                )
            else:
                await emit_event(
                    "debug_retry_stopped",
                    {
                        "step": step_idx,
                        "attempt": attempt,
                        "reason": retry_decision.reason,
                        "duplicate_count": retry_decision.duplicate_count,
                    },
                )
                break

        if last_result is None:
            # Defensive fallback; execute_attempt should always run at least once.
            last_result = ExecutionResult(
                success=False,
                command=command,
                cwd="",
                stderr="Debug loop exited without executing command.",
                return_code=1,
            )

        return DebugLoopResult(
            success=False,
            result=last_result,
            attempts=max_retries + 1,
            last_analysis=last_analysis,
        )
