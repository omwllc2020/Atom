from typing import Dict, List, Any
import uuid
from datetime import datetime

class TaskMemory:
    def __init__(self):
        self.tasks: Dict[str, Dict[str, Any]] = {}

    def create_task(self, prompt: str, plan: Any) -> str:
        task_id = str(uuid.uuid4())
        self.tasks[task_id] = {
            'id': task_id,
            'prompt': prompt,
            'plan': plan,
            'files_touched': [],
            'commands_run': [],
            'failures': [],
            'result': None,
            'created_at': datetime.utcnow().isoformat(),
            'updated_at': datetime.utcnow().isoformat(),
        }
        return task_id

    def log_file_touched(self, task_id: str, file_path: str):
        self.tasks[task_id]['files_touched'].append(file_path)
        self.tasks[task_id]['updated_at'] = datetime.utcnow().isoformat()

    def log_command(self, task_id: str, command: str, output: Any):
        self.tasks[task_id]['commands_run'].append({'command': command, 'output': output, 'timestamp': datetime.utcnow().isoformat()})
        self.tasks[task_id]['updated_at'] = datetime.utcnow().isoformat()

    def log_failure(self, task_id: str, failure: Any):
        self.tasks[task_id]['failures'].append({'failure': failure, 'timestamp': datetime.utcnow().isoformat()})
        self.tasks[task_id]['updated_at'] = datetime.utcnow().isoformat()

    def set_result(self, task_id: str, result: Any):
        self.tasks[task_id]['result'] = result
        self.tasks[task_id]['updated_at'] = datetime.utcnow().isoformat()

    def get_task(self, task_id: str) -> Dict[str, Any]:
        return self.tasks.get(task_id, {})

    def get_all_tasks(self) -> List[Dict[str, Any]]:
        return list(self.tasks.values())
