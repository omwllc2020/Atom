from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from atom_platform.services.dependency_graph import DependencyGraph
from atom_platform.services.milestone_tracker import MilestoneTracker
from atom_platform.services.roadmap_planner import RoadmapPlanner
from memory.roadmap_memory import RoadmapMemory


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ProjectPlanningService:
    """Coordinates roadmap planning, dependency checks, milestone tracking, and persistence."""

    def __init__(self, roadmap_memory: RoadmapMemory):
        self.roadmap_memory = roadmap_memory
        self.roadmap_planner = RoadmapPlanner()
        self.milestone_tracker = MilestoneTracker()
        self.dependency_graph = DependencyGraph()

    def create_project_plan(self, goal: str) -> Dict[str, Any]:
        project = self.roadmap_planner.create_roadmap(goal)
        return self.roadmap_memory.create_project(project)

    def list_projects(self) -> List[Dict[str, Any]]:
        projects = self.roadmap_memory.list_projects()
        return sorted(projects, key=lambda item: item.get("created_at", ""), reverse=True)

    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        return self.roadmap_memory.get_project(project_id)

    def get_milestones(self, project_id: str) -> Optional[List[Dict[str, Any]]]:
        project = self.get_project(project_id)
        if not project:
            return None
        milestones = project.get("milestones") or []
        return sorted(milestones, key=lambda item: int(item.get("order", 0)))

    def _get_milestone(self, project: Dict[str, Any], milestone_id: str) -> Optional[Dict[str, Any]]:
        for milestone in project.get("milestones") or []:
            if isinstance(milestone, dict) and milestone.get("id") == milestone_id:
                return milestone
        return None

    def begin_milestone_execution(
        self,
        *,
        project_id: str,
        milestone_id: str,
        session_id: str,
    ) -> Dict[str, Any]:
        project = self.get_project(project_id)
        if not project:
            raise ValueError("Project not found")

        milestone = self._get_milestone(project, milestone_id)
        if not milestone:
            raise ValueError("Milestone not found")

        is_blocked, blocked_by = self.dependency_graph.blocked_dependencies(milestone, project)
        if is_blocked:
            reason = f"Waiting for dependencies: {', '.join(blocked_by)}"
            self.milestone_tracker.set_milestone_status(project, milestone_id, "blocked", reason=reason)
            self.roadmap_memory.save_project(project)
            return {
                "project": project,
                "milestone": milestone,
                "blocked": True,
                "blocked_by": blocked_by,
                "ordered_tasks": self.dependency_graph.topological_order(milestone.get("tasks") or []),
            }

        self.milestone_tracker.set_milestone_status(
            project,
            milestone_id,
            "in_progress",
            session_id=session_id,
            reason="Execution started",
        )
        self.roadmap_memory.save_project(project)

        ordered_tasks = self.dependency_graph.topological_order(milestone.get("tasks") or [])
        return {
            "project": project,
            "milestone": milestone,
            "blocked": False,
            "blocked_by": [],
            "ordered_tasks": ordered_tasks,
        }

    def complete_milestone_execution(
        self,
        *,
        project_id: str,
        milestone_id: str,
        success: bool,
        session_id: str,
    ) -> Dict[str, Any]:
        project = self.get_project(project_id)
        if not project:
            raise ValueError("Project not found")

        milestone = self._get_milestone(project, milestone_id)
        if not milestone:
            raise ValueError("Milestone not found")

        new_status = "completed" if success else "blocked"
        reason = "Execution completed" if success else "Execution failed"
        self.milestone_tracker.set_milestone_status(
            project,
            milestone_id,
            new_status,
            reason=reason,
            session_id=session_id,
        )

        for task in milestone.get("tasks") or []:
            if not isinstance(task, dict):
                continue
            task["status"] = "completed" if success else "blocked"

        # Keep epic status in sync with milestone progress.
        epic_lookup = {epic.get("id"): epic for epic in project.get("epics") or [] if isinstance(epic, dict)}
        epic_id = milestone.get("epic_id")
        if epic_id in epic_lookup:
            epic_statuses = [
                m.get("status")
                for m in project.get("milestones") or []
                if isinstance(m, dict) and m.get("epic_id") == epic_id
            ]
            if epic_statuses and all(s == "completed" for s in epic_statuses):
                epic_lookup[epic_id]["status"] = "completed"
            elif any(s == "blocked" for s in epic_statuses):
                epic_lookup[epic_id]["status"] = "blocked"
            elif any(s == "in_progress" for s in epic_statuses):
                epic_lookup[epic_id]["status"] = "in_progress"
            else:
                epic_lookup[epic_id]["status"] = "not_started"
            epic_lookup[epic_id]["updated_at"] = _now()

        project["updated_at"] = _now()
        self.roadmap_memory.save_project(project)
        return project

    def build_milestone_prompt(self, project: Dict[str, Any], milestone: Dict[str, Any], ordered_tasks: List[Dict[str, Any]]) -> str:
        lines = [
            f"Project goal: {project.get('goal', '')}",
            f"Milestone: {milestone.get('title', '')}",
            f"Milestone description: {milestone.get('description', '')}",
            "Execute these dependent subtasks in order:",
        ]
        for idx, task in enumerate(ordered_tasks, start=1):
            title = task.get("title", f"Task {idx}")
            desc = task.get("description", "")
            deps = task.get("depends_on") or []
            dep_note = f" (depends_on={','.join(deps)})" if deps else ""
            lines.append(f"{idx}. {title}{dep_note} - {desc}")
        lines.append("Use the current Atom execution workflow and verify outcomes.")
        return "\n".join(lines)
