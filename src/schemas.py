from enum import Enum
from pydantic import BaseModel, ConfigDict, Field

class TaskType(str, Enum):
    PR_REVIEW = 'pr_review'
    CI_REPAIR = 'ci_repair'
    ISSUE_REPAIR = 'issue_repair'

class ActionType(str, Enum):
    LIST_FILES = 'list_files'
    READ_FILE = 'read_file'
    REPLACE_TEXT = 'replace_text'
    GET_DIFF = 'get_diff'
    RUN_TESTS = 'run_tests'
    FINISH = 'finish'

class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

class TaskContext(StrictModel):
    # Constructed by trusted runtime, never by the planner.
    task_type: TaskType
    task: str
    evidence: str = Field(max_length=100_000)
    writable_paths: tuple[str, ...] = ()

class Action(StrictModel):
    action: ActionType
    path: str | None = Field(default=None, max_length=512)
    old_text: str | None = Field(default=None, max_length=20000)
    new_text: str | None = Field(default=None, max_length=20000)
    rationale: str = Field(default='', max_length=2000)
    summary: str | None = Field(default=None, max_length=8000)

class PolicyDecision(StrictModel):
    allowed: bool
    reason: str

class ToolResult(StrictModel):
    ok: bool
    action: ActionType
    output: str = ''
    denied: bool = False
    exit_code: int | None = None
