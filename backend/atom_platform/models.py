from datetime import datetime, timezone
from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional
import uuid


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


from typing import Any, Dict, List, Optional, Literal


class PlanTask(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    description: str
    status: str = "pending"
    # when True the orchestrator will attempt to execute this step concurrently with
    # other adjacent parallelizable tasks instead of strictly sequential order
    parallelizable: bool = False
    # mode determines how the task should be executed by agents; safe-auto is the
    # conservative default.
    mode: Literal["observe", "suggest", "safe-auto", "full-auto"] = "safe-auto"
    # signals that human approval is required before running the task; once
    # approved the orchestrator may resume execution.
    requires_approval: bool = False
    approved: bool = False


class DevelopmentPlan(BaseModel):
    session_id: str
    prompt: str
    tasks: List[PlanTask]
    created_at: str = Field(default_factory=utc_now_iso)


class ExecutionResult(BaseModel):
    success: bool
    command: str
    cwd: str
    stdout: str = ""
    stderr: str = ""
    return_code: int = 0
    duration_seconds: float = 0.0


class DebugSuggestion(BaseModel):
    summary: str
    possible_causes: List[str]
    recommended_fixes: List[str]


class SessionEvent(BaseModel):
    type: str
    payload: Dict[str, Any]
    timestamp: str = Field(default_factory=utc_now_iso)


class DevelopmentSession(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: Optional[str] = None
    title: str
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)
    latest_plan: Optional[DevelopmentPlan] = None
    events: List[SessionEvent] = Field(default_factory=list)
    # Worktree isolation metadata
    worktree_enabled: bool = False
    worktree_path: Optional[str] = None
    worktree_branch: Optional[str] = None
    worktree_status: Optional[str] = None  # 'active', 'committed', 'merged', 'abandoned'


class CreateSessionRequest(BaseModel):
    title: Optional[str] = None
    user_id: Optional[str] = None
    use_worktree: bool = False  # Enable isolated worktree execution


class PlanRequest(BaseModel):
    prompt: str
    # optional mode to apply to all tasks in the generated plan
    mode: Optional[Literal["observe", "suggest", "safe-auto", "full-auto"]] = None


class SessionPlanRequest(BaseModel):
    session_id: str
    prompt: str
    # optional mode for plan generation (see PlanRequest.mode)
    mode: Optional[Literal["observe", "suggest", "safe-auto", "full-auto"]] = None


class ExecuteCommandRequest(BaseModel):
    command: str
    cwd: Optional[str] = None
    timeout_seconds: int = 30


class SessionExecuteRequest(BaseModel):
    session_id: str
    command: str
    cwd: Optional[str] = None
    timeout_seconds: int = 30


class WriteFileRequest(BaseModel):
    relative_path: str
    content: str


class ReadFileRequest(BaseModel):
    relative_path: str


class DebugRequest(BaseModel):
    command: str
    stderr: str
    stdout: Optional[str] = ""


MilestoneStatus = Literal["not_started", "in_progress", "blocked", "completed"]


class ProjectTask(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    description: str
    status: MilestoneStatus = "not_started"
    depends_on: List[str] = Field(default_factory=list)


class ProjectMilestone(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    epic_id: str
    order: int
    title: str
    description: str
    status: MilestoneStatus = "not_started"
    depends_on: List[str] = Field(default_factory=list)
    tasks: List[ProjectTask] = Field(default_factory=list)
    session_id: Optional[str] = None
    status_reason: Optional[str] = None
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class ProjectEpic(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    description: str
    status: MilestoneStatus = "not_started"
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class ProjectRoadmap(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    goal: str
    status: MilestoneStatus = "not_started"
    epics: List[ProjectEpic] = Field(default_factory=list)
    milestones: List[ProjectMilestone] = Field(default_factory=list)
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class ProjectPlanRequest(BaseModel):
    goal: str
