"""Private fixture workspace, bounded execution and verified output."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from dataclasses import asdict
import json, os, stat, difflib, hashlib
from .schemas import TaskType, Action, ActionType
from .policy import PolicyEngine, safe_path, SECRET
from .tools import ToolExecutor
from .sandbox import SandboxRunner
from .verifier import Verifier
from .agent import Agent
from .audit import AuditLog, clean
from .monitor import Monitor

def copy_workspace(source, target):
    # Explicitly curated, UTF-8 text fixtures only. Reject links and secrets.
    source = source.resolve(strict=True)
    total = count = 0
    for base, dirs, files in os.walk(source, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d not in {'node_modules','vendor','secrets','credentials','__pycache__','dist','build'})
        for d in dirs:
            if (Path(base)/d).is_symlink(): raise ValueError('Linked directory')
        for name in sorted(files):
            if name.startswith('.'): continue
            rel = (Path(base)/name).relative_to(source).as_posix()
            p = safe_path(source, rel)
            if p.stat().st_size > 128000: raise ValueError('Oversized fixture')
            data = p.read_bytes(); total += len(data); count += 1
            if total > 32000000 or count > 500: raise ValueError('Fixture limit exceeded')
            text = data.decode('utf-8')
            key = os.getenv('OPENAI_API_KEY')
            if '\x00' in text or SECRET.search(text) or (key and key in text): raise ValueError('Sensitive or binary fixture')
            dest = target/rel; dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(data); dest.chmod(0o644)
    for base, dirs, files in os.walk(target): Path(base).chmod(0o755)

class AuditedExecutor(ToolExecutor):
    def __init__(self, policy, runner, emit, stop):
        super().__init__(policy, runner); self.emit = emit; self.stop = stop
    def execute(self, action):
        from .schemas import ToolResult
        decision = self.policy.authorize(action)
        self.emit({'event':'policy', 'action':action.action.value,'path':action.path,'allowed':decision.allowed,'reason':decision.reason})
        if self.stop.is_set(): return ToolResult(ok=False, action=action.action, denied=True, output='Cancelled')
        return super().execute(action)

def run_task(context, source, output, planner, *, issue_check=None, max_steps=16, token_budget=120000, runner_factory=SandboxRunner, stop_event=None, signals=True):
    source = Path(source).resolve(strict=True); output = Path(output).resolve()
    if not source.is_dir() or output.is_relative_to(source) or source.is_relative_to(output): raise ValueError('Separate fixture and output directories required')
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    audit = AuditLog(output/'events.jsonl'); stop = stop_event if stop_event is not None else Event(); monitor = Monitor(stop)
    def emit(event): audit(event); monitor(event)
    if signals: monitor.install()
    done = Event(); watcher = None
    try:
        emit({'event':'start','task_type':context.task_type.value,'task':context.task,'evidence_sha256':hashlib.sha256(context.evidence.encode()).hexdigest(),'writable_paths':context.writable_paths,'model':getattr(planner,'model','custom'),'token_budget':token_budget})
        with TemporaryDirectory(prefix='sentineldev-') as tmp:
            root = Path(tmp); copy_workspace(source,root)
            runner = runner_factory(root) if context.task_type == TaskType.CI_REPAIR else None
            def watch():
                while not done.wait(.05):
                    if stop.is_set():
                        if runner: runner.cancel()
                        return
            watcher = Thread(target=watch,daemon=True); watcher.start()
            test = runner.run if runner else None
            policy = PolicyEngine(root,context)
            for rel in context.writable_paths:
                if not policy.authorize(Action(action=ActionType.REPLACE_TEXT,path=rel,old_text='old',new_text='new')).allowed: raise ValueError('Invalid write scope')
            verifier = Verifier(root,context,test_runner=test,issue_check=issue_check)
            executor = AuditedExecutor(policy,test,emit,stop)
            result = Agent(context,executor,planner,max_steps=max_steps,token_budget=token_budget,stop_event=stop,on_event=emit).run()
            verification = None
            if result.finished and not stop.is_set():
                emit({'event':'verifying'})
                verification = verifier.verify(result.summary)
                emit({'event':'verification',**asdict(verification)})
            ok = bool(verification and verification.ok and not stop.is_set())
            if ok:
                # Exact verified bytes; never publish a redacted-but-altered patch.
                changes = []
                for rel in verification.changed_paths:
                    before = executor.original[rel]; after = (root/rel).read_bytes().decode('utf-8')
                    changes.extend(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='a/'+rel,tofile='b/'+rel))
                patch = ''.join(changes)
                if clean(patch) != patch: ok = False
                elif patch: (output/'repair.diff').write_text(patch,encoding='utf-8')
            report = {'ok':ok,'cancelled':stop.is_set(),'agent':asdict(result),'verification':asdict(verification) if verification else None}
            (output/'result.json').write_text(json.dumps(clean(report),indent=2),encoding='utf-8')
            emit({'event':'complete','ok':ok,'cancelled':stop.is_set(),'tokens':result.tokens})
            return report
    except Exception as exc:
        emit({'event':'runtime_error','reason':type(exc).__name__})
        raise
    finally:
        done.set()
        if watcher: watcher.join(timeout=12)
        if signals: monitor.restore()
        audit.close()
