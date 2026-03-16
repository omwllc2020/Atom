from backend.orchestrator.evaluation import TaskEvaluationEngine


def test_task_evaluation_scores_and_detects_regressions():
    engine = TaskEvaluationEngine()

    task = {
        "commands_run": [
            {"command": "npm run test", "output": {"success": False}},
            {"command": "echo hello", "output": {"success": True}},
        ],
    }
    report = {
        "task_goal": "Add feature",
        "final_status": "failed",
        "files_changed": ["src/App.js"],
        "commands_run": [{"command": "npm run test", "success": False}],
        "verification_results": [{"verified": False, "step": 0, "attempt": 0}],
        "errors_encountered": [{"source": "step_failed"}],
        "retries_attempted": {"attempt_count": 2, "recoveries": []},
        "commit_rollback_outcome": {"summary": {"commit_attempted": False, "rollback_attempted": True}},
        "why_changes_made": "Attempted to satisfy requirements.",
        "artifact_references": {"screenshots": [], "diagnostics": [], "logs": [], "research": []},
    }
    events = [
        {"type": "agent_action", "payload": {"tools": ["read_file", "write_file"]}},
        {
            "type": "debug_recovery_decision",
            "payload": {
                "reason": "dependency_resolution_error",
                "recovery_command": "npm install --legacy-peer-deps",
            },
        },
    ]
    history = [
        {
            "session_id": "previous-success-task",
            "status": "completed",
            "commands_run": [{"command": "npm run test", "output": {"success": True}}],
        }
    ]

    artifacts = engine.build(
        task_id="task-1",
        task=task,
        events=events,
        report=report,
        final_status="failed",
        historical_tasks=history,
    )

    assert artifacts.evaluation["task_id"] == "task-1"
    assert 0 <= artifacts.evaluation["score"] <= 100
    assert artifacts.strategy_observations
    assert artifacts.regressions
    assert artifacts.regressions[0]["command"] == "npm run test"
