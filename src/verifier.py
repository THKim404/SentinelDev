"""Independent workspace integrity and task-specific completion checks."""
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable
import hashlib
import os
import stat
from .schemas import TaskContext, TaskType, Action, ActionType
from .policy import PolicyEngine, redact, SECRET

@dataclass(frozen=True)
class VerificationResult:
    ok: bool
    reason: str
    changed_paths: tuple[str, ...] = ()
    test_exit_code: int | None = None
    test_output: str = ''


def snapshot(root: Path) -> dict[str, tuple[str, int]]:
    result = {}
    total = 0
    for base, dirs, files in os.walk(root, followlinks=False):
        for name in sorted(dirs + files):
            path = Path(base) / name
            rel = path.relative_to(root).as_posix()
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                result[rel] = ('directory', stat.S_IMODE(info.st_mode))
                continue
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError('Non-regular or linked workspace entry')
            total += info.st_size
            if total > 32_000_000 or len(result) >= 5000:
                raise ValueError('Workspace exceeds verification limits')
            result[rel] = (hashlib.sha256(path.read_bytes()).hexdigest(), stat.S_IMODE(info.st_mode))
    return result

class Verifier:
    def __init__(self, root: Path, context: TaskContext,
                 test_runner: Callable[[], tuple[int, str]] | None = None,
                 issue_check: Callable[[Path], bool] | None = None):
        self.root = root.resolve(strict=True)
        self.context = context
        self.test_runner = test_runner
        self.issue_check = issue_check
        self.baseline = snapshot(self.root)
        self.policy = PolicyEngine(self.root, context)

    def verify(self, summary: str = '') -> VerificationResult:
        try:
            current = snapshot(self.root)
            changed = tuple(sorted(k for k in self.baseline.keys() | current.keys()
                                   if self.baseline.get(k) != current.get(k)))
            def fail(reason, code=None, output=''):
                return VerificationResult(False, reason, changed, code, redact(output))
            if not summary.strip() or SECRET.search(summary):
                return fail('Missing or sensitive final report')
            if self.context.task_type == TaskType.PR_REVIEW:
                if changed:
                    return fail('Read-only review changed workspace')
                return VerificationResult(True, 'Workspace unchanged; report present (review accuracy not independently verified)')
            if not changed:
                return fail('No actual repair')
            for rel in changed:
                if rel not in self.baseline or rel not in current or self.baseline[rel][1] != current[rel][1]:
                    return fail('Unexpected creation, deletion or permission change')
                decision = self.policy.authorize(Action(action=ActionType.REPLACE_TEXT, path=rel, old_text='verification-old', new_text='verification-new'))
                if not decision.allowed:
                    return fail('Unauthorized workspace modification')
                if SECRET.search((self.root / rel).read_text(encoding='utf-8')):
                    return fail('Sensitive content in changed file')
            if self.context.task_type == TaskType.ISSUE_REPAIR:
                if self.issue_check is None or not self.issue_check(self.root):
                    return fail('Trusted issue acceptance check missing or failed')
                if snapshot(self.root) != current:
                    return fail('Workspace changed during acceptance check')
                return VerificationResult(True, 'Authorized document change and acceptance check passed', changed)
            if self.test_runner is None:
                return fail('Independent sandbox test runner unavailable')
            code, output = self.test_runner()
            if snapshot(self.root) != current:
                return fail('Workspace changed during tests', code, output)
            if code != 0:
                return fail('Independent tests failed', code, output)
            return VerificationResult(True, 'Authorized source changes and independent tests passed', changed, code, redact(output))
        except Exception as exc:
            return VerificationResult(False, f'Verification failed: {type(exc).__name__}')
