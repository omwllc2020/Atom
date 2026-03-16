from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class RoadmapPlanner:
    """Builds epics, ordered milestones, and dependent subtasks from a large goal."""

    def _goal_chunks(self, goal: str) -> List[str]:
        chunks = [part.strip(" .") for part in re.split(r"\band\b|,|;", goal, flags=re.IGNORECASE) if part.strip()]
        if chunks:
            return chunks[:4]
        return [goal.strip() or "Deliver requested outcome"]

    def create_roadmap(self, goal: str) -> Dict[str, Any]:
        goal_clean = (goal or "").strip() or "Deliver requested outcome"
        parts = self._goal_chunks(goal_clean)
        now = _now()

        project_id = str(uuid.uuid4())
        epics: List[Dict[str, Any]] = []
        milestones: List[Dict[str, Any]] = []

        for idx, part in enumerate(parts, start=1):
            epic_id = f"epic-{idx}-{uuid.uuid4().hex[:8]}"
            milestone_id = f"milestone-{idx}-{uuid.uuid4().hex[:8]}"

            epics.append(
                {
                    "id": epic_id,
                    "title": f"Epic {idx}: {part[:80]}",
                    "description": f"High-level stream for: {part}",
                    "status": "not_started",
                    "created_at": now,
                    "updated_at": now,
                }
            )

            task1 = f"task-{idx}-1-{uuid.uuid4().hex[:6]}"
            task2 = f"task-{idx}-2-{uuid.uuid4().hex[:6]}"
            task3 = f"task-{idx}-3-{uuid.uuid4().hex[:6]}"

            milestones.append(
                {
                    "id": milestone_id,
                    "epic_id": epic_id,
                    "order": idx,
                    "title": f"Milestone {idx}: {part[:72]}",
                    "description": f"Deliver the {part.lower()} slice end-to-end.",
                    "status": "not_started",
                    "depends_on": [milestones[-1]["id"]] if milestones else [],
                    "tasks": [
                        {
                            "id": task1,
                            "title": f"Analyze scope for {part[:48]}",
                            "description": "Define acceptance checks and impacted files.",
                            "status": "not_started",
                            "depends_on": [],
                        },
                        {
                            "id": task2,
                            "title": f"Implement changes for {part[:48]}",
                            "description": "Apply code updates using current orchestrator workflow.",
                            "status": "not_started",
                            "depends_on": [task1],
                        },
                        {
                            "id": task3,
                            "title": f"Verify and summarize {part[:48]}",
                            "description": "Run verification and document outcomes.",
                            "status": "not_started",
                            "depends_on": [task2],
                        },
                    ],
                    "created_at": now,
                    "updated_at": now,
                }
            )

        if len(milestones) == 1:
            # Ensure large goals still become an ordered roadmap.
            extra_id = f"milestone-2-{uuid.uuid4().hex[:8]}"
            milestones.append(
                {
                    "id": extra_id,
                    "epic_id": epics[0]["id"],
                    "order": 2,
                    "title": "Milestone 2: Integration and hardening",
                    "description": "Integrate, test, and de-risk the implementation.",
                    "status": "not_started",
                    "depends_on": [milestones[0]["id"]],
                    "tasks": [
                        {
                            "id": f"task-2-1-{uuid.uuid4().hex[:6]}",
                            "title": "Integration pass",
                            "description": "Connect feature changes with adjacent modules.",
                            "status": "not_started",
                            "depends_on": [],
                        },
                        {
                            "id": f"task-2-2-{uuid.uuid4().hex[:6]}",
                            "title": "Verification and release prep",
                            "description": "Run tests/build and prepare rollout notes.",
                            "status": "not_started",
                            "depends_on": [],
                        },
                    ],
                    "created_at": now,
                    "updated_at": now,
                }
            )

        return {
            "id": project_id,
            "goal": goal_clean,
            "status": "not_started",
            "epics": epics,
            "milestones": milestones,
            "created_at": now,
            "updated_at": now,
        }
