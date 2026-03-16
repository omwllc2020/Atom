import asyncio
import sys
from pathlib import Path


backend_path = Path(__file__).parent.parent
workspace_path = backend_path.parent
sys.path.insert(0, str(backend_path))
sys.path.insert(0, str(workspace_path))

from atom_platform.services.workspace_cleanup import WorkspaceDiskCleanup
from atom_platform.services.orchestrator import AtomDevelopmentOrchestrator


def test_workspace_cleanup_removes_only_safe_targets(tmp_path):
    workspace = tmp_path / "repo"
    workspace.mkdir(parents=True, exist_ok=True)

    # Generated artifacts/caches that are safe to remove.
    safe_targets = [
        workspace / "node_modules",
        workspace / ".venv",
        workspace / "build",
        workspace / "nested" / "dist",
    ]
    for target in safe_targets:
        target.mkdir(parents=True, exist_ok=True)
        (target / "temp.bin").write_text("x" * 128)

    # Source-like folder that must not be deleted.
    src = workspace / "src"
    src.mkdir(parents=True, exist_ok=True)
    (src / "main.py").write_text("print('ok')\n")

    cleaner = WorkspaceDiskCleanup(workspace, low_free_threshold_percent=99.0, check_interval_seconds=0)

    # Force low-space behavior by stubbing usage stats.
    usage_before = {
        "path": str(workspace),
        "total_bytes": 100,
        "used_bytes": 95,
        "free_bytes": 5,
        "free_percent": 5.0,
        "used_percent": 95.0,
    }
    usage_after = {
        "path": str(workspace),
        "total_bytes": 100,
        "used_bytes": 80,
        "free_bytes": 20,
        "free_percent": 20.0,
        "used_percent": 80.0,
    }
    calls = {"count": 0}

    def fake_usage():
        calls["count"] += 1
        return usage_before if calls["count"] == 1 else usage_after

    cleaner.get_disk_usage = fake_usage  # type: ignore[assignment]

    report = cleaner.monitor_and_cleanup(force_check=True)

    assert report["checked"] is True
    assert report["cleaned"] is True
    assert report["bytes_freed"] == 15

    assert not (workspace / "node_modules").exists()
    assert not (workspace / ".venv").exists()
    assert not (workspace / "build").exists()
    assert not (workspace / "nested" / "dist").exists()

    # Source folder remains intact.
    assert (workspace / "src").exists()
    assert (workspace / "src" / "main.py").exists()


def test_workspace_cleanup_skips_when_space_ok(tmp_path):
    workspace = tmp_path / "repo"
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / "node_modules").mkdir(parents=True, exist_ok=True)

    cleaner = WorkspaceDiskCleanup(workspace, low_free_threshold_percent=10.0, check_interval_seconds=0)

    cleaner.get_disk_usage = lambda: {
        "path": str(workspace),
        "total_bytes": 100,
        "used_bytes": 50,
        "free_bytes": 50,
        "free_percent": 50.0,
        "used_percent": 50.0,
    }  # type: ignore[assignment]

    report = cleaner.monitor_and_cleanup(force_check=True)

    assert report["checked"] is True
    assert report["cleaned"] is False
    assert report["reason"] == "space_above_threshold"
    assert (workspace / "node_modules").exists()


def test_orchestrator_logs_cleanup_action(monkeypatch):
    async def run_flow():
        orchestrator = AtomDevelopmentOrchestrator(Path("/workspaces/Atom"))
        session = await orchestrator.create_session(title="Cleanup logging test")

        async def fake_append_event(session_id, event_type, payload):
            return None

        monkeypatch.setattr(orchestrator.memory, "append_event", fake_append_event)
        monkeypatch.setattr(
            orchestrator.workspace_cleanup,
            "monitor_and_cleanup",
            lambda: {
                "checked": True,
                "cleaned": True,
                "threshold_percent": 10.0,
                "bytes_freed": 1024,
                "actions": [{"category": "node_modules", "path": "/workspaces/Atom/node_modules", "deleted": True}],
                "usage_before": {"free_percent": 4.2},
                "usage_after": {"free_percent": 12.1},
            },
        )

        await orchestrator._run_workspace_cleanup_if_needed(session.id, trigger="unit_test")

        task = orchestrator.task_memory.get_task(session.id)
        commands = task.get("commands_run", [])
        assert any(cmd.get("command") == "auto_workspace_cleanup" for cmd in commands)

    asyncio.run(run_flow())
