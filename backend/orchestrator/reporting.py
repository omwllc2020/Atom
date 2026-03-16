from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Set


@dataclass
class TaskReportArtifacts:
    report: Dict[str, Any]
    patch_summary: Dict[str, Any]


class TaskReportFormatter:
    """Builds structured execution reports and reviewer-oriented patch summaries."""

    def _collect_files_changed(self, task: Dict[str, Any], events: Iterable[Dict[str, Any]]) -> List[str]:
        files: Set[str] = set(task.get("files_touched") or [])
        for event in events:
            payload = event.get("payload") or {}
            if event.get("type") == "file_written":
                rel = payload.get("relative_path")
                if rel:
                    files.add(rel)
            modified = payload.get("files_modified")
            if isinstance(modified, list):
                for item in modified:
                    if isinstance(item, str) and item.strip():
                        files.add(item.strip())
        return sorted(files)

    def _collect_verification_results(self, events: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        for event in events:
            if event.get("type") != "step_verified":
                continue
            payload = event.get("payload") or {}
            results.append(
                {
                    "step": payload.get("step"),
                    "verified": bool(payload.get("verified")),
                    "attempt": payload.get("attempt"),
                }
            )
        return results

    def _collect_errors(self, task: Dict[str, Any], events: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
        errors: List[Dict[str, Any]] = list(task.get("failures") or [])
        for event in events:
            if event.get("type") not in {"step_failed", "worker_error", "debug_suggestion", "error_parsed"}:
                continue
            errors.append(
                {
                    "source": event.get("type"),
                    "payload": event.get("payload") or {},
                    "timestamp": event.get("timestamp"),
                }
            )
        return errors

    def _collect_retries(self, events: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
        recovered: List[Dict[str, Any]] = []
        scheduled: List[Dict[str, Any]] = []
        for event in events:
            payload = event.get("payload") or {}
            if event.get("type") == "step_recovered":
                recovered.append(payload)
            if event.get("type") == "debug_retry_scheduled":
                scheduled.append(payload)
        return {
            "scheduled": scheduled,
            "recoveries": recovered,
            "attempt_count": len(scheduled) + len(recovered),
        }

    def _commit_rollback_outcome(self, task: Dict[str, Any], events: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
        git_commit_events = []
        git_rollback_events = []
        worktree_events = []

        task_worktree = task.get("worktree") if isinstance(task.get("worktree"), dict) else {}

        for event in events:
            event_type = event.get("type")
            payload = event.get("payload") or {}
            if event_type == "git_commit":
                git_commit_events.append(payload)
            elif event_type == "git_rollback":
                git_rollback_events.append(payload)
            elif event_type in {
                "worktree_committed",
                "worktree_merged",
                "worktree_merge_failed",
                "worktree_cleaned",
            }:
                worktree_events.append({"type": event_type, "payload": payload})

        return {
            "git_commits": git_commit_events,
            "git_rollbacks": git_rollback_events,
            "worktree": {
                "metadata": task_worktree,
                "events": worktree_events,
            },
            "summary": {
                "commit_attempted": bool(git_commit_events or any(e["type"] == "worktree_committed" for e in worktree_events)),
                "rollback_attempted": bool(git_rollback_events),
                "merge_attempted": any(e["type"].startswith("worktree_merge") for e in worktree_events),
                "merge_succeeded": any(e["type"] == "worktree_merged" for e in worktree_events),
            },
        }

    def _collect_artifact_refs(self, task: Dict[str, Any], events: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
        screenshots: List[str] = []
        diagnostics: List[str] = []
        logs: List[str] = []
        research_refs: List[Dict[str, str]] = []

        for event in events:
            payload = event.get("payload") or {}
            if event.get("type") in {"visual_debug_completed", "browser_inspection"}:
                inspection = payload.get("inspection") or {}
                shot = inspection.get("screenshot_path")
                diag = inspection.get("diagnostics_path")
                if isinstance(shot, str) and shot:
                    screenshots.append(shot)
                if isinstance(diag, str) and diag:
                    diagnostics.append(diag)

            if event.get("type") == "command_log":
                logs.append(f"event:{event.get('timestamp')}")

        for entry in task.get("commands_run") or []:
            output = entry.get("output") if isinstance(entry, dict) else {}
            if not isinstance(output, dict):
                continue
            if isinstance(output.get("logs"), list) and output.get("logs"):
                logs.append(f"command:{entry.get('command', '')}")
            inspection = output.get("inspection")
            if isinstance(inspection, dict):
                shot = inspection.get("screenshot_path")
                diag = inspection.get("diagnostics_path")
                if isinstance(shot, str) and shot:
                    screenshots.append(shot)
                if isinstance(diag, str) and diag:
                    diagnostics.append(diag)

        for research in task.get("research_history") or []:
            for source in research.get("sources") or []:
                url = source.get("url") if isinstance(source, dict) else None
                title = source.get("title") if isinstance(source, dict) else None
                if url:
                    research_refs.append({"title": title or "source", "url": url})

        return {
            "screenshots": sorted(set(screenshots)),
            "diagnostics": sorted(set(diagnostics)),
            "logs": sorted(set(logs)),
            "research": research_refs,
        }

    def _build_review_summary(
        self,
        *,
        task_goal: str,
        status: str,
        files_changed: List[str],
        verification_results: List[Dict[str, Any]],
        errors: List[Dict[str, Any]],
    ) -> str:
        verified_total = len(verification_results)
        verified_passed = len([v for v in verification_results if v.get("verified")])
        error_count = len(errors)

        file_fragment = "no tracked file changes"
        if files_changed:
            preview = ", ".join(files_changed[:4])
            if len(files_changed) > 4:
                preview += f", +{len(files_changed) - 4} more"
            file_fragment = f"changes in {preview}"

        return (
            f"Task '{task_goal}' finished with status '{status}'. "
            f"Review notes: {file_fragment}; "
            f"verification passed {verified_passed}/{verified_total}; "
            f"errors observed: {error_count}."
        )

    def build(
        self,
        *,
        task_id: str,
        task: Dict[str, Any],
        events: List[Dict[str, Any]],
        final_status: str,
        fallback_reason: Optional[str] = None,
    ) -> TaskReportArtifacts:
        goal = task.get("prompt") or "Task execution"
        files_changed = self._collect_files_changed(task, events)
        verification_results = self._collect_verification_results(events)
        errors = self._collect_errors(task, events)
        retries = self._collect_retries(events)
        commit_rollback = self._commit_rollback_outcome(task, events)
        artifact_refs = self._collect_artifact_refs(task, events)

        commands_run = []
        for item in task.get("commands_run") or []:
            if not isinstance(item, dict):
                continue
            commands_run.append(
                {
                    "command": item.get("command"),
                    "timestamp": item.get("timestamp"),
                    "success": (item.get("output") or {}).get("success") if isinstance(item.get("output"), dict) else None,
                    "return_code": (item.get("output") or {}).get("return_code") if isinstance(item.get("output"), dict) else None,
                }
            )

        patch_changes = []
        if files_changed:
            for file_path in files_changed:
                patch_changes.append(
                    {
                        "file": file_path,
                        "summary": f"Updated `{file_path}` to support task goal '{goal}'.",
                    }
                )
        else:
            patch_changes.append(
                {
                    "file": "(no-file-tracking)",
                    "summary": "No file-level tracking was captured; command-only execution likely.",
                }
            )

        patch_summary = {
            "task_id": task_id,
            "status": final_status,
            "file_changes": patch_changes,
            "review_summary": self._build_review_summary(
                task_goal=goal,
                status=final_status,
                files_changed=files_changed,
                verification_results=verification_results,
                errors=errors,
            ),
        }

        why_changes = task.get("result") or {}
        why_text = "Implemented the requested task workflow and verification outcomes."
        if isinstance(why_changes, dict) and isinstance(why_changes.get("reason"), str) and why_changes.get("reason"):
            why_text = why_changes.get("reason")
        if fallback_reason:
            why_text = fallback_reason

        report = {
            "task_id": task_id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "task_goal": goal,
            "final_status": final_status,
            "files_changed": files_changed,
            "commands_run": commands_run,
            "verification_results": verification_results,
            "errors_encountered": errors,
            "retries_attempted": retries,
            "commit_rollback_outcome": commit_rollback,
            "why_changes_made": why_text,
            "artifact_references": artifact_refs,
            "patch_summary": patch_summary,
            "review_summary": patch_summary["review_summary"],
        }

        return TaskReportArtifacts(report=report, patch_summary=patch_summary)


def normalize_session_events(session: Any) -> List[Dict[str, Any]]:
    if session is None:
        return []
    events = getattr(session, "events", None)
    if not events:
        return []
    normalized: List[Dict[str, Any]] = []
    for event in events:
        if hasattr(event, "model_dump"):
            normalized.append(event.model_dump())
        elif isinstance(event, dict):
            normalized.append(event)
    return normalized
