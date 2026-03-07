from pathlib import Path
from typing import List, Dict, Any

def read_file(path: str) -> str:
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()

def write_file(path: str, content: str) -> None:
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)

def list_files(directory: str = '.') -> List[str]:
    return [str(p) for p in Path(directory).rglob('*') if p.is_file()]

def search_code(query: str, directory: str = '.') -> List[Dict[str, Any]]:
    results = []
    for p in Path(directory).rglob('*'):
        if p.is_file():
            try:
                with open(p, 'r', encoding='utf-8', errors='ignore') as f:
                    for i, line in enumerate(f, 1):
                        if query in line:
                            results.append({'file': str(p), 'line': i, 'content': line.strip()})
            except Exception:
                continue
    return results
