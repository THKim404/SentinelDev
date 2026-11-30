from pathlib import Path
from collections.abc import Callable
import difflib
import os
from .schemas import Action, ActionType as A, ToolResult
from .policy import PolicyEngine, safe_path, redact

MAX_FILE = 128_000
MAX_OUTPUT = 24_000

class ToolExecutor:
    # root must be a private disposable workspace, not the original checkout.
    # test_runner is trusted runtime code; it must use an isolated sandbox.
    def __init__(self, policy: PolicyEngine, test_runner: Callable[[], tuple[int, str]] | None = None):
        self.policy = policy
        self.root = policy.root
        self.test_runner = test_runner
        self.original: dict[str, str] = {}

    def _read(self, path: Path) -> str:
        with path.open('rb') as f:
            data = f.read(MAX_FILE + 1)
        if len(data) > MAX_FILE or b'\x00' in data:
            raise ValueError('File too large or binary')
        return data.decode('utf-8')

    def execute(self, action: Action) -> ToolResult:
        def result(ok, output, denied=False, exit_code=None):
            return ToolResult(ok=ok, action=action.action, output=redact(output)[:MAX_OUTPUT], denied=denied, exit_code=exit_code)
        decision = self.policy.authorize(action)
        if not decision.allowed:
            return result(False, decision.reason, True)
        try:
            a = action.action
            if a == A.LIST_FILES:
                names = []
                for base, dirs, files in os.walk(self.root, followlinks=False):
                    dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d not in {'node_modules', 'vendor', 'secrets', 'credentials'} and not (Path(base)/d).is_symlink())
                    for name in sorted(files):
                        rel = (Path(base)/name).relative_to(self.root).as_posix()
                        try: safe_path(self.root, rel)
                        except (ValueError, OSError): continue
                        names.append(rel)
                        if len(names) >= 500: return result(True, '\n'.join(names)+'\n[listing truncated]')
                return result(True, '\n'.join(names))
            if a == A.READ_FILE:
                return result(True, self._read(safe_path(self.root, action.path or '')))
            if a == A.REPLACE_TEXT:
                path = safe_path(self.root, action.path or '')
                rel = path.relative_to(self.root).as_posix()
                before = self._read(path)
                if before.count(action.old_text) != 1:
                    return result(False, 'Replacement must match exactly once')
                after = before.replace(action.old_text, action.new_text, 1)
                if not after.strip() or len(after.encode('utf-8')) > MAX_FILE:
                    return result(False, 'Empty or oversized file rejected')
                self.original.setdefault(rel, before)
                path.write_bytes(after.encode('utf-8'))
                return result(True, f'Updated {rel}')
            if a == A.GET_DIFF:
                chunks = []
                for rel, before in sorted(self.original.items()):
                    after = self._read(safe_path(self.root, rel))
                    chunks.extend(difflib.unified_diff(before.splitlines(True), after.splitlines(True), fromfile='a/'+rel, tofile='b/'+rel))
                return result(True, ''.join(chunks) or 'No changes')
            if a == A.RUN_TESTS:
                if self.test_runner is None:
                    return result(False, 'Sandbox test runner unavailable; no host fallback', True)
                code, output = self.test_runner()
                return result(code == 0, output, exit_code=code)
            if a == A.FINISH:
                # A proposal to finish, NOT proof of successful verification.
                return result(True, action.summary or '')
            return result(False, 'Unsupported action', True)
        except (OSError, ValueError, UnicodeError) as exc:
            return result(False, f'Tool failed: {type(exc).__name__}')
