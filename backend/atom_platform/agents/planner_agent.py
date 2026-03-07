from typing import List

from atom_platform.models import DevelopmentPlan, PlanTask


class PlannerAgent:
    """Creates a starter implementation plan from a user task."""

    def generate_plan(self, session_id: str, prompt: str) -> DevelopmentPlan:
        prompt_clean = prompt.strip()
        # the first task is always understanding requirements
        # the next three are analysis subtasks that can be executed in parallel
        steps: List[PlanTask] = [
            PlanTask(
                title="Understand requirements",
                description=f"Break down user goal: {prompt_clean[:160]}",
            ),
            PlanTask(
                title="Analyze repository",
                description="Inspect code structure, entrypoints, and dependencies.",
                parallelizable=True,
            ),
            PlanTask(
                title="Search codebase",
                description="Look for relevant functions, classes, and patterns.",
                parallelizable=True,
            ),
            PlanTask(
                title="Discover config files",
                description="Find and summarize configuration files in the repo.",
                parallelizable=True,
            ),
            PlanTask(
                title="Scaffold implementation",
                description="Create or update files and core logic for the requested feature.",
            ),
            PlanTask(
                title="Validate behavior",
                description="Run checks/tests and verify the result matches requirements.",
            ),
            PlanTask(
                title="Summarize delivery",
                description="Return what changed, execution results, and any follow-up steps.",
            ),
        ]
        return DevelopmentPlan(session_id=session_id, prompt=prompt_clean, tasks=steps)

