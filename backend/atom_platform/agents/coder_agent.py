from atom_platform.tools import read_file, write_file, list_files, search_code
from typing import Any, Dict

class CoderAgent:
    """Modifies code using the tool layer: reads, writes, searches code."""
    def read(self, path: str) -> str:
        return read_file(path)

    def write(self, path: str, content: str) -> None:
        write_file(path, content)

    def search(self, query: str, directory: str = '.') -> list[Dict[str, Any]]:
        return search_code(query, directory)

    def list(self, directory: str = '.') -> list[str]:
        return list_files(directory)
