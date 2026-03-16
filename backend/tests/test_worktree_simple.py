"""Basic integration tests for TaskWorktreeManager."""

import importlib.util
from pathlib import Path
from uuid import uuid4

import pytest

worktree_module_path = Path(__file__).parent.parent / "tools" / "worktree.py"
spec = importlib.util.spec_from_file_location("worktree_module", worktree_module_path)
if spec is None or spec.loader is None:
    raise RuntimeError(f"Unable to load module at {worktree_module_path}")
worktree_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worktree_module)
TaskWorktreeManager = worktree_module.TaskWorktreeManager


@pytest.fixture
def worktree_manager() -> TaskWorktreeManager:
    manager = TaskWorktreeManager(Path("/workspaces/Atom"))
    if not manager._is_git_repo():
        pytest.skip("Not a git repository")
    return manager


def _unique_task_id(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:8]}"


def test_worktree_manager_create_get_commit_and_cleanup(worktree_manager: TaskWorktreeManager) -> None:
    task_id = _unique_task_id("wt")
    created = worktree_manager.create_worktree(task_id)

    assert created["success"] is True
    assert created.get("worktree_path")
    assert created.get("branch_name")

    worktree_path = Path(created["worktree_path"])
    try:
        assert worktree_path.exists()
        assert worktree_path.is_dir()

        assert worktree_manager.get_worktree_path(task_id) == str(worktree_path)

        info = worktree_manager.get_worktree_info(task_id)
        assert info is not None
        assert info["branch"] == created["branch_name"]
        assert info["base_branch"] == "HEAD"

        listed = worktree_manager.list_worktrees()
        assert task_id in listed

        diff = worktree_manager.get_diff(task_id)
        assert diff is not None

        commit_result = worktree_manager.commit_changes(task_id, "test: no-op commit")
        assert commit_result["success"] is True
        assert commit_result.get("no_changes") is True
    finally:
        cleanup_result = worktree_manager.remove_worktree(task_id, force=True)
        assert cleanup_result["success"] is True
        assert worktree_manager.get_worktree_path(task_id) is None


def test_worktree_manager_handles_multiple_worktrees(worktree_manager: TaskWorktreeManager) -> None:
    base_count = len(worktree_manager.list_worktrees())
    task_ids = [_unique_task_id("wtm") for _ in range(3)]

    try:
        for task_id in task_ids:
            result = worktree_manager.create_worktree(task_id)
            assert result["success"] is True

        listed = worktree_manager.list_worktrees()
        for task_id in task_ids:
            assert task_id in listed

        assert len(listed) >= base_count + len(task_ids)
    finally:
        for task_id in task_ids:
            if worktree_manager.get_worktree_path(task_id):
                removed = worktree_manager.remove_worktree(task_id, force=True)
                assert removed["success"] is True

    assert len(worktree_manager.list_worktrees()) == base_count
