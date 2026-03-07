import subprocess
from typing import Dict, Any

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
