from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any, Dict, List, Optional


class WorkspaceDiskCleanup:
    """Monitors disk usage and performs safe workspace/cache cleanup when space is low."""

    def __init__(
        self,
        workspace_root: Path,
        *,
        low_free_threshold_percent: float = 10.0,
        check_interval_seconds: int = 30,
    ):
        self.workspace_root = Path(workspace_root).resolve()
        self.low_free_threshold_percent = float(low_free_threshold_percent)
        self.check_interval_seconds = max(0, int(check_interval_seconds))
        self._last_check_ts = 0.0
        self._last_cleanup_ts = 0.0

        self._workspace_targets = {
            "node_modules": {"node_modules"},
            "venv": {".venv"},
            "build_artifacts": {
                "build",
                "dist",
                ".next",
                "out",
                "coverage",
                ".pytest_cache",
                "__pycache__",
            },
        }

    def monitor_and_cleanup(self, *, force_check: bool = False) -> Dict[str, Any]:
        now = time.time()
        if not force_check and self.check_interval_seconds > 0:
            if now - self._last_check_ts < self.check_interval_seconds:
                return {
                    "checked": False,
                    "cleaned": False,
                    "reason": "check_interval_not_elapsed",
                    "last_cleanup_ts": self._last_cleanup_ts,
                }

        self._last_check_ts = now
        usage = self.get_disk_usage()
        should_clean = usage["free_percent"] < self.low_free_threshold_percent

        report: Dict[str, Any] = {
            "checked": True,
            "cleaned": False,
            "usage_before": usage,
            "threshold_percent": self.low_free_threshold_percent,
            "actions": [],
            "bytes_freed": 0,
        }

        if not should_clean:
            report["reason"] = "space_above_threshold"
            return report

        actions: List[Dict[str, Any]] = []
        actions.extend(self._clean_workspace_named_dirs("node_modules"))
        actions.extend(self._clean_workspace_named_dirs("venv"))
        actions.extend(self._clean_workspace_named_dirs("build_artifacts"))
        actions.extend(self._clean_npm_cache())
        actions.extend(self._clean_pip_cache())

        usage_after = self.get_disk_usage()
        bytes_freed = max(0, usage_after["free_bytes"] - usage["free_bytes"])

        report.update(
            {
                "cleaned": True,
                "actions": actions,
                "usage_after": usage_after,
                "bytes_freed": bytes_freed,
            }
        )
        self._last_cleanup_ts = now
        return report

    def get_disk_usage(self) -> Dict[str, Any]:
        monitor_path = self._monitor_path()
        usage = shutil.disk_usage(monitor_path)
        total = usage.total or 1
        free_percent = (usage.free / total) * 100.0
        used_percent = (usage.used / total) * 100.0
        return {
            "path": str(monitor_path),
            "total_bytes": int(usage.total),
            "used_bytes": int(usage.used),
            "free_bytes": int(usage.free),
            "free_percent": round(free_percent, 2),
            "used_percent": round(used_percent, 2),
        }

    def _monitor_path(self) -> Path:
        if str(self.workspace_root).startswith("/workspaces"):
            return Path("/workspaces")
        return self.workspace_root

    def _clean_workspace_named_dirs(self, target_group: str) -> List[Dict[str, Any]]:
        names = self._workspace_targets.get(target_group, set())
        if not names:
            return []

        actions: List[Dict[str, Any]] = []
        for dir_path in self._iter_workspace_dirs_by_name(names):
            action = self._remove_dir(dir_path, category=target_group)
            if action is not None:
                actions.append(action)
        return actions

    def _iter_workspace_dirs_by_name(self, names: set[str]):
        stack: List[Path] = [self.workspace_root]
        while stack:
            current = stack.pop()
            try:
                entries = list(current.iterdir())
            except Exception:
                continue

            for entry in entries:
                if not entry.is_dir():
                    continue
                if entry.name == ".git":
                    continue
                if entry.name in names:
                    yield entry
                    continue
                stack.append(entry)

    def _clean_npm_cache(self) -> List[Dict[str, Any]]:
        home = Path.home()
        candidates = [home / ".npm"]
        return self._remove_dirs(candidates, category="npm_cache")

    def _clean_pip_cache(self) -> List[Dict[str, Any]]:
        home = Path.home()
        candidates = [home / ".cache" / "pip"]
        return self._remove_dirs(candidates, category="pip_cache")

    def _remove_dirs(self, candidates: List[Path], *, category: str) -> List[Dict[str, Any]]:
        actions: List[Dict[str, Any]] = []
        for path in candidates:
            action = self._remove_dir(path, category=category)
            if action is not None:
                actions.append(action)
        return actions

    def _remove_dir(self, path: Path, *, category: str) -> Optional[Dict[str, Any]]:
        target = Path(path)
        if not target.exists() or not target.is_dir():
            return None

        # Safety guard: only remove known generated directories.
        safe_name = target.name in {
            "node_modules",
            ".venv",
            "build",
            "dist",
            ".next",
            "out",
            "coverage",
            ".pytest_cache",
            "__pycache__",
            ".npm",
            "pip",
        }
        if not safe_name:
            return {
                "category": category,
                "path": str(target),
                "deleted": False,
                "reason": "unsafe_target_name",
            }

        size_before = self._dir_size_bytes(target)
        try:
            shutil.rmtree(target)
            return {
                "category": category,
                "path": str(target),
                "deleted": True,
                "bytes_before": size_before,
            }
        except Exception as exc:
            return {
                "category": category,
                "path": str(target),
                "deleted": False,
                "bytes_before": size_before,
                "error": str(exc),
            }

    def _dir_size_bytes(self, path: Path) -> int:
        total = 0
        stack = [path]
        while stack:
            cur = stack.pop()
            try:
                entries = list(cur.iterdir())
            except Exception:
                continue
            for entry in entries:
                if entry.is_dir():
                    stack.append(entry)
                    continue
                try:
                    total += entry.stat().st_size
                except Exception:
                    continue
        return total
