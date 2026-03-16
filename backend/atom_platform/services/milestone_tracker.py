from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List


_ALLOWED = {"not_started", "in_progress", "blocked", "completed"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class MilestoneTracker:
    """Applies milestone/project status transitions."""

    def set_milestone_status(
        self,
        project: Dict[str, Any],
        milestone_id: str,
        status: str,
        *,
        reason: str = "",
        session_id: str = "",
    ) -> Dict[str, Any]:
        normalized = status if status in _ALLOWED else "not_started"

        for milestone in project.get("milestones") or []:
            if not isinstance(milestone, dict):
                continue
            if milestone.get("id") != milestone_id:
                continue
            milestone["status"] = normalized
            milestone["updated_at"] = _now()
            if reason:
                milestone["status_reason"] = reason
            if session_id:
                milestone["session_id"] = session_id
            break

        self.refresh_project_status(project)
        project["updated_at"] = _now()
        return project

    def refresh_project_status(self, project: Dict[str, Any]) -> Dict[str, Any]:
        milestones: List[Dict[str, Any]] = [
            m for m in (project.get("milestones") or []) if isinstance(m, dict)
        ]
        statuses = [m.get("status") for m in milestones]

        if not milestones:
            project["status"] = "not_started"
            return project

        if all(status == "completed" for status in statuses):
            project["status"] = "completed"
        elif any(status == "blocked" for status in statuses):
            project["status"] = "blocked"
        elif any(status == "in_progress" for status in statuses):
            project["status"] = "in_progress"
        else:
            project["status"] = "not_started"

        return project
