from __future__ import annotations

from collections import defaultdict, deque
from typing import Any, Dict, List, Set, Tuple


class DependencyGraph:
    """Utilities for validating and ordering milestone subtasks by dependencies."""

    def validate_dependencies(self, tasks: List[Dict[str, Any]]) -> List[str]:
        known_ids = {
            task.get("id")
            for task in tasks
            if isinstance(task, dict) and isinstance(task.get("id"), str)
        }
        issues: List[str] = []

        for task in tasks:
            if not isinstance(task, dict):
                continue
            task_id = task.get("id")
            deps = task.get("depends_on") or []
            if not isinstance(deps, list):
                issues.append(f"Task {task_id} has invalid depends_on type")
                continue
            for dep in deps:
                if dep not in known_ids:
                    issues.append(f"Task {task_id} depends on unknown task {dep}")
        return issues

    def topological_order(self, tasks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        index: Dict[str, Dict[str, Any]] = {}
        indegree: Dict[str, int] = defaultdict(int)
        outgoing: Dict[str, Set[str]] = defaultdict(set)

        for task in tasks:
            if not isinstance(task, dict):
                continue
            task_id = task.get("id")
            if not isinstance(task_id, str):
                continue
            index[task_id] = task
            indegree.setdefault(task_id, 0)

        for task in index.values():
            task_id = task["id"]
            deps = task.get("depends_on") or []
            if not isinstance(deps, list):
                continue
            for dep in deps:
                if dep in index and task_id not in outgoing[dep]:
                    outgoing[dep].add(task_id)
                    indegree[task_id] += 1

        queue = deque(sorted([task_id for task_id, d in indegree.items() if d == 0]))
        ordered_ids: List[str] = []

        while queue:
            node = queue.popleft()
            ordered_ids.append(node)
            for nxt in sorted(outgoing[node]):
                indegree[nxt] -= 1
                if indegree[nxt] == 0:
                    queue.append(nxt)

        # If there is a cycle, append remaining nodes in stable order.
        if len(ordered_ids) < len(index):
            for task_id in sorted(index.keys()):
                if task_id not in ordered_ids:
                    ordered_ids.append(task_id)

        return [index[task_id] for task_id in ordered_ids]

    def blocked_dependencies(self, milestone: Dict[str, Any], project: Dict[str, Any]) -> Tuple[bool, List[str]]:
        depends_on = milestone.get("depends_on") or []
        if not isinstance(depends_on, list) or not depends_on:
            return False, []

        milestones = project.get("milestones") or []
        status_by_id = {
            item.get("id"): item.get("status")
            for item in milestones
            if isinstance(item, dict)
        }

        missing = [dep for dep in depends_on if status_by_id.get(dep) != "completed"]
        return bool(missing), missing
