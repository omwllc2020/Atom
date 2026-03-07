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
        self._ensure_files()

    def _ensure_files(self):
        for f in [self.tasks_file, self.fixes_file, self.repo_file]:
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

    # search across all memories
    def search(self, query: str) -> Dict[str, List[Any]]:
        q = query.lower()
        results = {"tasks": [], "fixes": [], "repo": []}
        for task in self.get_tasks():
            if q in json.dumps(task).lower():
                results["tasks"].append(task)
        for fix in self.get_fixes():
            if q in json.dumps(fix).lower():
                results["fixes"].append(fix)
        for pat in self.get_repo_patterns():
            if q in json.dumps(pat).lower():
                results["repo"].append(pat)
        return results
