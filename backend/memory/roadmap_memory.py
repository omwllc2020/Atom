import json
from pathlib import Path
from typing import Any, Dict, List, Optional


class RoadmapMemory:
    """Persistent storage for project-level roadmap planning state."""

    def __init__(self, storage_dir: Path):
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.projects_file = self.storage_dir / "projects.json"
        if not self.projects_file.exists():
            self.projects_file.write_text("[]")

    def _load(self) -> List[Dict[str, Any]]:
        try:
            data = json.loads(self.projects_file.read_text())
            if isinstance(data, list):
                return data
        except Exception:
            pass
        return []

    def _save(self, projects: List[Dict[str, Any]]) -> None:
        self.projects_file.write_text(json.dumps(projects, indent=2))

    def create_project(self, project: Dict[str, Any]) -> Dict[str, Any]:
        projects = self._load()
        projects.append(project)
        self._save(projects)
        return project

    def list_projects(self) -> List[Dict[str, Any]]:
        return self._load()

    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        for project in self._load():
            if project.get("id") == project_id:
                return project
        return None

    def save_project(self, project: Dict[str, Any]) -> Dict[str, Any]:
        projects = self._load()
        updated: List[Dict[str, Any]] = []
        replaced = False
        for item in projects:
            if item.get("id") == project.get("id"):
                updated.append(project)
                replaced = True
            else:
                updated.append(item)

        if not replaced:
            updated.append(project)

        self._save(updated)
        return project
