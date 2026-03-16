from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple


@dataclass
class TaskEvaluationArtifacts:
	evaluation: Dict[str, Any]
	strategy_observations: List[Dict[str, Any]]
	regressions: List[Dict[str, Any]]


class TaskEvaluationEngine:
	"""Scores task outcomes, extracts strategy signals, and detects regressions."""

	_REPORT_REQUIRED_FIELDS = [
		"task_goal",
		"final_status",
		"files_changed",
		"commands_run",
		"verification_results",
		"errors_encountered",
		"retries_attempted",
		"commit_rollback_outcome",
		"why_changes_made",
		"artifact_references",
	]

	def _normalize_events(self, events: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
		normalized: List[Dict[str, Any]] = []
		for event in events:
			if isinstance(event, dict):
				normalized.append(event)
		return normalized

	def _status_score(self, final_status: str) -> Tuple[int, str]:
		status = (final_status or "").strip().lower()
		if status == "completed":
			return 30, "completed"
		if status == "running":
			return 12, "running"
		return 0, status or "unknown"

	def _verification_score(self, report: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
		checks = report.get("verification_results") or []
		if not isinstance(checks, list) or not checks:
			return 10, {"total": 0, "passed": 0, "ratio": 0.0}

		passed = len([item for item in checks if isinstance(item, dict) and item.get("verified")])
		total = len(checks)
		ratio = passed / total if total else 0.0
		return int(round(25 * ratio)), {"total": total, "passed": passed, "ratio": ratio}

	def _retry_score(self, report: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
		retry_info = report.get("retries_attempted") or {}
		if not isinstance(retry_info, dict):
			return 5, {"attempt_count": 0, "recoveries": 0}

		attempt_count = int(retry_info.get("attempt_count") or 0)
		recoveries = len(retry_info.get("recoveries") or []) if isinstance(retry_info.get("recoveries"), list) else 0

		if attempt_count <= 0:
			return 15, {"attempt_count": attempt_count, "recoveries": recoveries}
		if recoveries > 0:
			return 10, {"attempt_count": attempt_count, "recoveries": recoveries}
		return 4, {"attempt_count": attempt_count, "recoveries": recoveries}

	def _git_outcome_score(self, report: Dict[str, Any], final_status: str) -> Tuple[int, Dict[str, Any]]:
		outcome = report.get("commit_rollback_outcome") or {}
		summary = outcome.get("summary") if isinstance(outcome, dict) else {}
		summary = summary if isinstance(summary, dict) else {}

		commit_attempted = bool(summary.get("commit_attempted"))
		rollback_attempted = bool(summary.get("rollback_attempted"))

		status = (final_status or "").lower()
		if status == "completed":
			score = 10 if commit_attempted else 6
		else:
			score = 10 if rollback_attempted else 5

		return score, {
			"commit_attempted": commit_attempted,
			"rollback_attempted": rollback_attempted,
			"merge_attempted": bool(summary.get("merge_attempted")),
			"merge_succeeded": bool(summary.get("merge_succeeded")),
		}

	def _report_completeness_score(self, report: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
		present = 0
		missing: List[str] = []

		for field in self._REPORT_REQUIRED_FIELDS:
			value = report.get(field)
			has_value = value is not None
			if isinstance(value, (list, dict, str)):
				has_value = bool(value)
			if has_value:
				present += 1
			else:
				missing.append(field)

		ratio = present / len(self._REPORT_REQUIRED_FIELDS)
		return int(round(20 * ratio)), {"present": present, "total": len(self._REPORT_REQUIRED_FIELDS), "missing": missing}

	def _grade(self, total_score: int) -> str:
		if total_score >= 90:
			return "A"
		if total_score >= 80:
			return "B"
		if total_score >= 70:
			return "C"
		if total_score >= 60:
			return "D"
		return "F"

	def _collect_tool_sequence(self, events: List[Dict[str, Any]]) -> List[str]:
		sequence: List[str] = []
		for event in events:
			if event.get("type") != "agent_action":
				continue
			payload = event.get("payload") or {}
			tools = payload.get("tools")
			if isinstance(tools, list):
				for tool in tools:
					if isinstance(tool, str) and tool not in sequence:
						sequence.append(tool)
		return sequence

	def _collect_fix_patterns(self, events: List[Dict[str, Any]]) -> List[Dict[str, str]]:
		patterns: List[Dict[str, str]] = []
		for event in events:
			payload = event.get("payload") or {}
			if event.get("type") == "debug_recovery_decision":
				reason = str(payload.get("reason") or "unknown")
				command = str(payload.get("recovery_command") or "")
				label = f"{reason}:{command}" if command else reason
				patterns.append(
					{
						"id": f"fix_pattern::{label}",
						"type": "fix_pattern",
						"label": label,
						"reason": reason,
						"recovery_command": command,
					}
				)
		return patterns

	def _is_verification_command(self, command: str) -> bool:
		lowered = (command or "").lower()
		markers = ["test", "pytest", "build", "lint", "verify", "check", "npm run", "pnpm", "yarn"]
		return any(marker in lowered for marker in markers)

	def _extract_command_results(self, task: Dict[str, Any]) -> Dict[str, bool]:
		outcomes: Dict[str, bool] = {}
		for item in task.get("commands_run") or []:
			if not isinstance(item, dict):
				continue
			command = item.get("command")
			output = item.get("output") if isinstance(item.get("output"), dict) else {}
			if not isinstance(command, str) or not command.strip():
				continue
			if not self._is_verification_command(command):
				continue
			outcomes[command.strip()] = bool(output.get("success"))
		return outcomes

	def _detect_regressions(
		self,
		*,
		task_id: str,
		final_status: str,
		task: Dict[str, Any],
		historical_tasks: List[Dict[str, Any]],
	) -> List[Dict[str, Any]]:
		if (final_status or "").lower() == "completed":
			return []

		current_outcomes = self._extract_command_results(task)
		if not current_outcomes:
			return []

		regressions: List[Dict[str, Any]] = []
		for previous in historical_tasks:
			if not isinstance(previous, dict):
				continue
			if previous.get("session_id") == task_id or previous.get("id") == task_id:
				continue
			if previous.get("status") != "completed":
				continue

			previous_commands = self._extract_command_results(previous)
			for command, success in current_outcomes.items():
				if success:
					continue
				if previous_commands.get(command) is True:
					regressions.append(
						{
							"task_id": task_id,
							"command": command,
							"baseline_task_id": previous.get("session_id") or previous.get("id"),
							"baseline_status": "passed",
							"current_status": "failed",
							"detected_at": datetime.now(timezone.utc).isoformat(),
						}
					)
		return regressions

	def build(
		self,
		*,
		task_id: str,
		task: Dict[str, Any],
		events: Iterable[Dict[str, Any]],
		report: Dict[str, Any],
		final_status: str,
		historical_tasks: Optional[List[Dict[str, Any]]] = None,
	) -> TaskEvaluationArtifacts:
		normalized_events = self._normalize_events(events)
		historical = historical_tasks or []

		status_score, status_meta = self._status_score(final_status)
		verification_score, verification_meta = self._verification_score(report)
		retry_score, retry_meta = self._retry_score(report)
		git_score, git_meta = self._git_outcome_score(report, final_status)
		completeness_score, completeness_meta = self._report_completeness_score(report)

		total = status_score + verification_score + retry_score + git_score + completeness_score
		total = max(0, min(total, 100))

		tool_sequence = self._collect_tool_sequence(normalized_events)
		fix_patterns = self._collect_fix_patterns(normalized_events)

		strategy_observations: List[Dict[str, Any]] = []
		if tool_sequence:
			strategy_observations.append(
				{
					"id": f"tool_sequence::{' > '.join(tool_sequence)}",
					"type": "tool_sequence",
					"label": " > ".join(tool_sequence),
					"outcome": "success" if (final_status or "").lower() == "completed" else "failure",
					"task_id": task_id,
					"timestamp": datetime.now(timezone.utc).isoformat(),
				}
			)
		for pattern in fix_patterns:
			strategy_observations.append(
				{
					**pattern,
					"outcome": "success" if (final_status or "").lower() == "completed" else "failure",
					"task_id": task_id,
					"timestamp": datetime.now(timezone.utc).isoformat(),
				}
			)

		regressions = self._detect_regressions(
			task_id=task_id,
			final_status=final_status,
			task=task,
			historical_tasks=historical,
		)

		evaluation = {
			"task_id": task_id,
			"evaluated_at": datetime.now(timezone.utc).isoformat(),
			"score": total,
			"grade": self._grade(total),
			"final_status": status_meta,
			"breakdown": {
				"status": {"score": status_score, "max": 30},
				"verification": {"score": verification_score, "max": 25, **verification_meta},
				"retries": {"score": retry_score, "max": 15, **retry_meta},
				"commit_or_rollback": {"score": git_score, "max": 10, **git_meta},
				"report_completeness": {"score": completeness_score, "max": 20, **completeness_meta},
			},
			"strategy_observations": strategy_observations,
			"regressions_detected": regressions,
		}

		return TaskEvaluationArtifacts(
			evaluation=evaluation,
			strategy_observations=strategy_observations,
			regressions=regressions,
		)

