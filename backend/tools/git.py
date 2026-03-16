import subprocess
from typing import Dict, Any

def git_status(cwd: str = None) -> str:
    try:
        result = subprocess.run('git status', shell=True, capture_output=True, text=True, cwd=cwd)
        return result.stdout
    except Exception as e:
        return str(e)

def git_diff(cwd: str = None) -> str:
    try:
        result = subprocess.run('git diff', shell=True, capture_output=True, text=True, cwd=cwd)
        return result.stdout
    except Exception as e:
        return str(e)

def git_commit(message: str, cwd: str = None) -> str:
    try:
        add = subprocess.run('git add .', shell=True, capture_output=True, text=True, cwd=cwd)
        commit = subprocess.run(f'git commit -m "{message}"', shell=True, capture_output=True, text=True, cwd=cwd)
        return commit.stdout + commit.stderr
    except Exception as e:
        return str(e)

def git_checkpoint(cwd: str = None) -> str:
    """Create a git checkpoint using stash."""
    try:
        result = subprocess.run('git stash push -u -m "atom_checkpoint"', shell=True, capture_output=True, text=True, cwd=cwd)
        return result.stdout + result.stderr
    except Exception as e:
        return str(e)

def git_rollback(cwd: str = None) -> str:
    """Rollback to the last checkpoint using stash."""
    try:
        result = subprocess.run('git stash pop', shell=True, capture_output=True, text=True, cwd=cwd)
        return result.stdout + result.stderr
    except Exception as e:
        return str(e)
