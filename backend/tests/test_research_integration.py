import asyncio
import sys
from pathlib import Path


backend_path = Path(__file__).parent.parent
workspace_path = backend_path.parent
sys.path.insert(0, str(backend_path))
sys.path.insert(0, str(workspace_path))

from atom_platform.services.orchestrator import AtomDevelopmentOrchestrator
from atom_platform.models import DevelopmentPlan, PlanTask
from backend.tools.research_policy import ResearchPolicy


def test_research_policy_triggers_for_expected_cases():
    policy = ResearchPolicy()

    dependency_case = policy.should_research(
        prompt="Fix ModuleNotFoundError for pandas",
        phase="debug",
        step_title="resolve imports",
    )
    assert dependency_case.should_research is True
    assert dependency_case.reason == "dependency_or_import_error"

    docs_case = policy.should_research(
        prompt="Write documentation summary for FastAPI startup events",
        phase="pre_edit",
        step_title="collect docs",
    )
    assert docs_case.should_research is True

    normal_case = policy.should_research(
        prompt="Rename variable in local file",
        phase="pre_edit",
        step_title="small cleanup",
    )
    assert normal_case.should_research is False


def test_orchestrator_records_research_history(monkeypatch):
    async def run_flow():
        orchestrator = AtomDevelopmentOrchestrator(Path("/workspaces/Atom"))

        # Avoid external network calls while still exercising integration points.
        monkeypatch.setattr(
            orchestrator.research_manager,
            "run",
            lambda query, max_results=3: {
                "query": query,
                "sources": [{"title": "FastAPI Docs", "url": "https://fastapi.tiangolo.com"}],
                "summary": {"summary": "Use startup events and dependency injection.", "bullets": ["Use startup events."]},
                "code_examples": [{"url": "https://fastapi.tiangolo.com", "language": "python", "code": "from fastapi import FastAPI"}],
            },
        )

        session = await orchestrator.create_session(title="Research Session")
        prompt = "Read documentation for FastAPI dependency errors and update implementation"
        session.latest_plan = DevelopmentPlan(
            session_id=session.id,
            prompt=prompt,
            tasks=[
                PlanTask(
                    title="Gather and apply research",
                    description="Use retrieved docs context in task execution",
                    mode="safe-auto",
                )
            ],
        )
        await orchestrator.memory.save_session(session)
        await orchestrator.execute_task_plan(session.id, max_retries=0)

        updated_session = await orchestrator.get_session(session.id)
        assert updated_session is not None
        assert any(event.type == "research_used" for event in updated_session.events)

        task_research = orchestrator.task_memory.get_research_history(session.id)
        assert len(task_research) >= 1
        assert task_research[0]["task_id"] == session.id

        long_term_research = orchestrator.long_term.get_research()
        assert any(item.get("task_id") == session.id for item in long_term_research)

    asyncio.run(run_flow())
