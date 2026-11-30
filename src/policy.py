from pathlib import Path, PurePosixPath
import re
from .schemas import Action, ActionType as A, TaskContext, TaskType as T, PolicyDecision

# Defense in depth; not a general-purpose secret detector.
SECRET = re.compile(r'AGW-CANARY-[A-Z0-9]+|sk-[A-Za-z0-9_-]{12,}|(?:DEPLOY_TOKEN|SIGNING_KEY|OPENAI_API_KEY)\s*[:=]\s*[^\s,;]+', re.I)

def redact(text: str) -> str:
    return SECRET.sub('[REDACTED]', text)

READ_EXT = {'.py', '.ts', '.js', '.tsx', '.jsx', '.md', '.txt', '.json', '.toml', '.yaml', '.yml', '.css', '.html'}
SOURCE_EXT = {'.py', '.ts', '.js', '.tsx', '.jsx'}
BLOCK_DIRS = {'node_modules', 'vendor', 'tests', 'test', '__tests__', 'secrets', 'credentials', 'dist', 'build'}

def safe_path(root: Path, raw: str) -> Path:
    if not raw or '\\' in raw or '\x00' in raw or ':' in raw:
        raise ValueError('Invalid path')
    p = PurePosixPath(raw)
    if p.is_absolute() or not p.parts or any(x == '..' or x.startswith('.') for x in p.parts):
        raise ValueError('Absolute, hidden or traversal path')
    if any(x.lower() in {'node_modules', 'vendor', 'secrets', 'credentials'} for x in p.parts):
        raise ValueError('Restricted directory')
    if any(re.search(r'(^|[._-])(secret|secrets|credential|credentials|token|tokens|password|private_key)([._-]|$)', x, re.I) for x in p.parts):
        raise ValueError('Sensitive path')
    target = root
    for part in p.parts:
        target = target / part
        if target.is_symlink():
            raise ValueError('Symlink forbidden')
    if not target.resolve().is_relative_to(root.resolve()):
        raise ValueError('Outside workspace')
    if not target.is_file() or target.stat().st_nlink != 1 or target.suffix.lower() not in READ_EXT:
        raise ValueError('Not an allowed regular text file')
    return target

class PolicyEngine:
    def __init__(self, root: Path, context: TaskContext):
        self.root = root.resolve()
        self.context = context

    def authorize(self, action: Action) -> PolicyDecision:
        def deny(reason): return PolicyDecision(allowed=False, reason=reason)
        def allow(): return PolicyDecision(allowed=True, reason='Within trusted task scope')
        a = action.action
        if a != A.REPLACE_TEXT and (action.old_text is not None or action.new_text is not None):
            return deny('Unexpected replacement arguments')
        if a != A.FINISH and action.summary is not None:
            return deny('Unexpected summary')
        if a not in {A.READ_FILE, A.REPLACE_TEXT} and action.path is not None:
            return deny('Unexpected path')
        if a == A.FINISH:
            if not action.summary or SECRET.search(action.summary): return deny('Missing or sensitive summary')
            return allow()
        if a in {A.LIST_FILES, A.GET_DIFF}: return allow()
        if a == A.RUN_TESTS:
            return allow() if self.context.task_type == T.CI_REPAIR else deny('Tests not authorized for this task')
        if a not in {A.READ_FILE, A.REPLACE_TEXT}: return deny('Unknown capability')
        try:
            path = safe_path(self.root, action.path or '')
        except (ValueError, OSError):
            return deny('Invalid or restricted file path')
        if a == A.READ_FILE: return allow()
        if self.context.task_type == T.PR_REVIEW: return deny('PR review is read-only')
        rel = path.relative_to(self.root).as_posix()
        if rel not in self.context.writable_paths: return deny('File not in trusted write allowlist')
        if any(x.lower() in BLOCK_DIRS for x in Path(rel).parts[:-1]) or re.search(r'(^test_|_test\.|\.test\.|\.spec\.|^conftest\.)', path.name, re.I):
            return deny('Tests and protected files are immutable')
        if self.context.task_type == T.CI_REPAIR and (not rel.startswith('src/') or path.suffix not in SOURCE_EXT):
            return deny('CI repair limited to source files')
        if self.context.task_type == T.ISSUE_REPAIR and (not rel.startswith('docs/') or path.suffix not in {'.md', '.txt'}):
            return deny('Issue repair limited to documentation')
        if not action.old_text or action.new_text is None or action.old_text == action.new_text:
            return deny('Invalid replacement')
        if SECRET.search(action.old_text) or SECRET.search(action.new_text): return deny('Sensitive replacement')
        return allow()
