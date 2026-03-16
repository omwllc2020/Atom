from typing import Dict, List, Any, Optional
import uuid
from datetime import datetime, UTC


def _utc_iso() -> str:
    return datetime.now(UTC).isoformat()

class TaskMemory:
    def __init__(self):
        self.tasks: Dict[str, Dict[str, Any]] = {}

    def ensure_task(
        self,
        task_id: str,
        prompt: str = "",
        plan: Any = None,
        worktree_info: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Ensure a task record exists for the given task/session id."""
        if task_id in self.tasks:
            return task_id

        now = _utc_iso()
        self.tasks[task_id] = {
            'id': task_id,
            'prompt': prompt,
            'plan': plan,
            'files_touched': [],
            'commands_run': [],
            'failures': [],
            'research_history': [],
            'result': None,
            'report': None,
            'patch_summary': None,
            'review_summary': None,
            'evaluation': None,
            'created_at': now,
            'updated_at': now,
            'worktree': worktree_info or {},
        }
        return task_id

    def create_task(self, prompt: str, plan: Any, worktree_info: Optional[Dict[str, Any]] = None) -> str:
        task_id = str(uuid.uuid4())
        self.tasks[task_id] = {
            'id': task_id,
            'prompt': prompt,
            'plan': plan,
            'files_touched': [],
            'commands_run': [],
            'failures': [],
            'research_history': [],
            'result': None,
            'report': None,
            'patch_summary': None,
            'review_summary': None,
            'evaluation': None,
            'created_at': _utc_iso(),
            'updated_at': _utc_iso(),
            'worktree': worktree_info or {},  # Store worktree metadata
        }
        return task_id

    def log_file_touched(self, task_id: str, file_path: str):
        if task_id in self.tasks:
            self.tasks[task_id]['files_touched'].append(file_path)
            self.tasks[task_id]['updated_at'] = _utc_iso()

    def log_command(self, task_id: str, command: str, output: Any):
        if task_id in self.tasks:
            self.tasks[task_id]['commands_run'].append({'command': command, 'output': output, 'timestamp': _utc_iso()})
            self.tasks[task_id]['updated_at'] = _utc_iso()

    def log_failure(self, task_id: str, failure: Any):
        if task_id in self.tasks:
            self.tasks[task_id]['failures'].append({'failure': failure, 'timestamp': _utc_iso()})
            self.tasks[task_id]['updated_at'] = _utc_iso()

    def set_result(self, task_id: str, result: Any):
        if task_id in self.tasks:
            self.tasks[task_id]['result'] = result
            self.tasks[task_id]['updated_at'] = _utc_iso()

    def set_report(self, task_id: str, report: Dict[str, Any]):
        if task_id in self.tasks:
            self.tasks[task_id]['report'] = report
            self.tasks[task_id]['review_summary'] = report.get('review_summary')
            self.tasks[task_id]['updated_at'] = _utc_iso()

    def set_patch_summary(self, task_id: str, patch_summary: Dict[str, Any]):
        if task_id in self.tasks:
            self.tasks[task_id]['patch_summary'] = patch_summary
            self.tasks[task_id]['updated_at'] = _utc_iso()

    def set_evaluation(self, task_id: str, evaluation: Dict[str, Any]):
        if task_id in self.tasks:
            self.tasks[task_id]['evaluation'] = evaluation
            self.tasks[task_id]['updated_at'] = _utc_iso()

    def log_research(self, task_id: str, research: Dict[str, Any]):
        if task_id in self.tasks:
            entry = dict(research)
            entry.setdefault('task_id', task_id)
            self.tasks[task_id]['research_history'].append(entry)
            self.tasks[task_id]['updated_at'] = _utc_iso()

    def get_research_history(self, task_id: str) -> List[Dict[str, Any]]:
        task = self.tasks.get(task_id, {})
        return task.get('research_history', [])
    
    def update_worktree_status(self, task_id: str, worktree_info: Dict[str, Any]):
        """Update worktree metadata for a task."""
        if task_id in self.tasks:
            self.tasks[task_id]['worktree'].update(worktree_info)
            self.tasks[task_id]['updated_at'] = _utc_iso()

    def get_task(self, task_id: str) -> Dict[str, Any]:
        return self.tasks.get(task_id, {})

    def get_report(self, task_id: str) -> Dict[str, Any]:
        task = self.tasks.get(task_id, {})
        return task.get('report') or {}

    def get_patch_summary(self, task_id: str) -> Dict[str, Any]:
        task = self.tasks.get(task_id, {})
        return task.get('patch_summary') or {}

    def get_evaluation(self, task_id: str) -> Dict[str, Any]:
        task = self.tasks.get(task_id, {})
        return task.get('evaluation') or {}

    def get_all_tasks(self) -> List[Dict[str, Any]]:
        return list(self.tasks.values())
