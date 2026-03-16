import json
from pathlib import Path
from typing import Any, Dict, List


class LongTermMemory:
    def __init__(self, storage_dir: Path):
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.tasks_file = self.storage_dir / "tasks.json"
        self.fixes_file = self.storage_dir / "fixes.json"
        self.repo_file = self.storage_dir / "repo_patterns.json"
        self.research_file = self.storage_dir / "research.json"
        self.evaluations_file = self.storage_dir / "evaluations.json"
        self.strategies_file = self.storage_dir / "strategies.json"
        self.regressions_file = self.storage_dir / "regressions.json"
        self._ensure_files()

    def _ensure_files(self):
        for f in [
            self.tasks_file,
            self.fixes_file,
            self.repo_file,
            self.research_file,
            self.evaluations_file,
            self.strategies_file,
            self.regressions_file,
        ]:
            if not f.exists():
                f.write_text("[]")

    def _load(self, path: Path) -> List[Any]:
        try:
            return json.loads(path.read_text())
        except Exception:
            return []

    def _save(self, path: Path, data: List[Any]):
        path.write_text(json.dumps(data, indent=2))

    # task history
    def record_task(self, task: Dict[str, Any]):
        tasks = self._load(self.tasks_file)
        tasks.append(task)
        self._save(self.tasks_file, tasks)

    def get_tasks(self) -> List[Dict[str, Any]]:
        return self._load(self.tasks_file)

    # fix history
    def record_fix(self, fix: Dict[str, Any]):
        fixes = self._load(self.fixes_file)
        fixes.append(fix)
        self._save(self.fixes_file, fixes)

    def get_fixes(self) -> List[Dict[str, Any]]:
        return self._load(self.fixes_file)

    # repo patterns
    def record_repo_pattern(self, pattern: Dict[str, Any]):
        patterns = self._load(self.repo_file)
        patterns.append(pattern)
        self._save(self.repo_file, patterns)

    def get_repo_patterns(self) -> List[Dict[str, Any]]:
        return self._load(self.repo_file)

    # research history
    def record_research(self, item: Dict[str, Any]):
        entries = self._load(self.research_file)
        entries.append(item)
        self._save(self.research_file, entries)

    def get_research(self) -> List[Dict[str, Any]]:
        return self._load(self.research_file)

    # evaluation history
    def record_evaluation(self, evaluation: Dict[str, Any]):
        evaluations = self._load(self.evaluations_file)
        evaluations.append(evaluation)
        self._save(self.evaluations_file, evaluations)

    def get_evaluations(self) -> List[Dict[str, Any]]:
        return self._load(self.evaluations_file)

    # strategy ranking
    def update_strategy_stats(self, observations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        stats = self._load(self.strategies_file)
        index = {
            item.get("id"): item
            for item in stats
            if isinstance(item, dict) and isinstance(item.get("id"), str)
        }

        for observation in observations or []:
            if not isinstance(observation, dict):
                continue
            strategy_id = observation.get("id")
            if not isinstance(strategy_id, str) or not strategy_id:
                continue

            entry = index.get(strategy_id)
            if not entry:
                entry = {
                    "id": strategy_id,
                    "type": observation.get("type") or "unknown",
                    "label": observation.get("label") or strategy_id,
                    "total": 0,
                    "successes": 0,
                    "failures": 0,
                    "success_rate": 0.0,
                    "last_seen": None,
                    "last_task_id": None,
                    "metadata": {},
                }
                stats.append(entry)
                index[strategy_id] = entry

            entry["total"] = int(entry.get("total", 0)) + 1
            if observation.get("outcome") == "success":
                entry["successes"] = int(entry.get("successes", 0)) + 1
            else:
                entry["failures"] = int(entry.get("failures", 0)) + 1

            total = max(1, int(entry.get("total", 1)))
            entry["success_rate"] = round(int(entry.get("successes", 0)) / total, 4)
            entry["last_seen"] = observation.get("timestamp")
            entry["last_task_id"] = observation.get("task_id")

            metadata = entry.get("metadata") if isinstance(entry.get("metadata"), dict) else {}
            for key in ["reason", "recovery_command"]:
                value = observation.get(key)
                if isinstance(value, str) and value:
                    metadata[key] = value
            entry["metadata"] = metadata

        self._save(self.strategies_file, stats)
        return stats

    def get_strategy_stats(self) -> List[Dict[str, Any]]:
        stats = self._load(self.strategies_file)
        return sorted(
            stats,
            key=lambda item: (
                -float(item.get("success_rate", 0.0)),
                -int(item.get("successes", 0)),
                -int(item.get("total", 0)),
            ),
        )

    def get_top_strategies(self, limit: int = 5, strategy_type: str = "") -> List[Dict[str, Any]]:
        ranked = self.get_strategy_stats()
        if strategy_type:
            ranked = [item for item in ranked if item.get("type") == strategy_type]
        return ranked[: max(0, limit)]

    def get_recovery_preferences(self) -> Dict[str, str]:
        preferences: Dict[str, str] = {}
        for item in self.get_top_strategies(limit=20, strategy_type="fix_pattern"):
            metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
            reason = metadata.get("reason")
            command = metadata.get("recovery_command")
            if not isinstance(reason, str) or not reason:
                continue
            if not isinstance(command, str) or not command:
                continue
            if float(item.get("success_rate", 0.0)) < 0.5:
                continue
            preferences[reason] = command
        return preferences

    # regression history
    def record_regressions(self, regressions: List[Dict[str, Any]]):
        if not regressions:
            return
        existing = self._load(self.regressions_file)
        existing.extend(regressions)
        self._save(self.regressions_file, existing)

    def get_regressions(self) -> List[Dict[str, Any]]:
        return self._load(self.regressions_file)

    # search across all memories
    def search(self, query: str) -> Dict[str, List[Any]]:
        q = query.lower()
        results = {"tasks": [], "fixes": [], "repo": [], "research": [], "evaluations": [], "regressions": []}
        for task in self.get_tasks():
            if q in json.dumps(task).lower():
                results["tasks"].append(task)
        for fix in self.get_fixes():
            if q in json.dumps(fix).lower():
                results["fixes"].append(fix)
        for pat in self.get_repo_patterns():
            if q in json.dumps(pat).lower():
                results["repo"].append(pat)
        for item in self.get_research():
            if q in json.dumps(item).lower():
                results["research"].append(item)
        for item in self.get_evaluations():
            if q in json.dumps(item).lower():
                results["evaluations"].append(item)
        for item in self.get_regressions():
            if q in json.dumps(item).lower():
                results["regressions"].append(item)
        return results
