from pathlib import Path


class FilesystemTool:
    """Safe filesystem access scoped to a workspace root."""

    def __init__(self, workspace_root: Path):
        self.workspace_root = Path(workspace_root).resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, relative_path: str) -> Path:
        target = (self.workspace_root / relative_path).resolve()
        if not str(target).startswith(str(self.workspace_root)):
            raise ValueError("Path escapes workspace root.")
        return target

    def write_text(self, relative_path: str, content: str) -> str:
        target = self._resolve(relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return str(target)

    def read_text(self, relative_path: str) -> str:
        target = self._resolve(relative_path)
        if not target.exists():
            raise FileNotFoundError(f"File not found: {relative_path}")
        return target.read_text(encoding="utf-8")

    def list_files(self, relative_path: str = ".") -> list[str]:
        base = self._resolve(relative_path)
        if not base.exists():
            return []
        if base.is_file():
            return [str(base.relative_to(self.workspace_root))]
        return sorted(
            str(path.relative_to(self.workspace_root))
            for path in base.rglob("*")
            if path.is_file()
        )

