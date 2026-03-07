import os
import subprocess
from pathlib import Path
from typing import List, Dict, Any

# === Tool Layer for Agent ===

class AgentTools:
    @staticmethod
    def read_file(path: str) -> str:
        with open(path, 'r', encoding='utf-8') as f:
            return f.read()

    @staticmethod
    def write_file(path: str, content: str) -> None:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)

    @staticmethod
    def list_files(directory: str = '.') -> List[str]:
        return [str(p) for p in Path(directory).rglob('*') if p.is_file()]

    @staticmethod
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

    @staticmethod
    def run_command(command: str, cwd: str = None) -> Dict[str, Any]:
        try:
            result = subprocess.run(command, shell=True, capture_output=True, text=True, cwd=cwd)
            return {
                'stdout': result.stdout,
                'stderr': result.stderr,
                'returncode': result.returncode
            }
        except Exception as e:
            return {'stdout': '', 'stderr': str(e), 'returncode': -1}

    @staticmethod
    def git_status(cwd: str = None) -> str:
        try:
            result = subprocess.run('git status', shell=True, capture_output=True, text=True, cwd=cwd)
            return result.stdout
        except Exception as e:
            return str(e)

    @staticmethod
    def git_commit(message: str, cwd: str = None) -> str:
        try:
            add = subprocess.run('git add .', shell=True, capture_output=True, text=True, cwd=cwd)
            commit = subprocess.run(f'git commit -m "{message}"', shell=True, capture_output=True, text=True, cwd=cwd)
            return commit.stdout + commit.stderr
        except Exception as e:
            return str(e)
