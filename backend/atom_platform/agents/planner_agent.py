from typing import List, Optional

from atom_platform.models import DevelopmentPlan, PlanTask


class PlannerAgent:
    """Creates a starter implementation plan from a user task."""

    def generate_plan(
        self, 
        session_id: str, 
        prompt: str,
        context: Optional[str] = None
    ) -> DevelopmentPlan:
        prompt_clean = prompt.strip()
        
        # If context is provided, it contains relevant files and past knowledge
        # The planner could use this to make better decisions about the plan
        # For now, we maintain the simple plan structure but note the context exists
        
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
        
        # If we have context, we could optionally add a step to review it
        # or modify the existing steps based on what files are relevant
        if context and len(context) > 100:
            # Insert a context review step early
            steps.insert(1, PlanTask(
                title="Review relevant context",
                description="Examine relevant files and past solutions identified by repo intelligence.",
                parallelizable=False,
            ))
        
        return DevelopmentPlan(session_id=session_id, prompt=prompt_clean, tasks=steps)

