"""Trusted Docker runner. Never accept commands or images from the planner."""
from pathlib import Path
import subprocess
import tempfile
import threading
import uuid
from .policy import redact

class SandboxRunner:
    def __init__(self, root: Path, *, image: str = 'node:22-bookworm-slim',
                 command: tuple[str, ...] = ('node', '--test'), timeout: int = 60):
        self.root = root.resolve(strict=True)
        if not self.root.is_dir() or self.root == Path('/'):
            raise ValueError('Expected private workspace directory')
        if not command or timeout <= 0:
            raise ValueError('Invalid trusted runner configuration')
        self.image, self.command, self.timeout = image, tuple(command), timeout
        self.cancelled = threading.Event()
        self._lock = threading.Lock()
        self._name = None

    def _remove(self, name: str) -> bool:
        try:
            p = subprocess.run(['docker', 'rm', '-f', name], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, timeout=10)
            return p.returncode == 0 or b'No such container' in p.stderr
        except (OSError, subprocess.TimeoutExpired):
            return False

    def cancel(self) -> None:
        self.cancelled.set()
        with self._lock:
            name = self._name
        if name:
            self._remove(name)

    def run(self) -> tuple[int, str]:
        name = 'sentineldev-' + uuid.uuid4().hex
        with self._lock:
            if self.cancelled.is_set() or self._name is not None:
                return 125, 'Runner cancelled or busy'
            self._name = name
        args = ['docker', 'run', '--rm', '--pull=never', '--name', name,
                '--network=none', '--read-only', '--cap-drop=ALL',
                '--security-opt=no-new-privileges', '--user=65534:65534',
                '--memory=512m', '--cpus=1', '--pids-limit=64',
                '--ulimit=nofile=256:256', '--log-driver=none',
                '--tmpfs', '/tmp:rw,noexec,nosuid,nodev,size=32m',
                '--mount', f'type=bind,source={self.root},target=/workspace,readonly',
                '--workdir=/workspace', '--env=HOME=/tmp', '--env=CI=true',
                '--env=TZ=Pacific/Auckland', '--entrypoint', self.command[0],
                self.image, *self.command[1:]]
        proc = None
        code, output = 125, 'Sandbox failed'
        try:
            # Drain output continuously but retain only a bounded prefix.
            with tempfile.TemporaryFile() as capture:
                proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                def drain():
                    remaining = 64000
                    while chunk := proc.stdout.read(4096):
                        if remaining > 0:
                            capture.write(chunk[:remaining]); remaining -= len(chunk[:remaining])
                reader = threading.Thread(target=drain, daemon=True)
                reader.start()
                import time
                deadline = time.monotonic() + self.timeout
                while proc.poll() is None and not self.cancelled.is_set() and time.monotonic() < deadline:
                    self.cancelled.wait(0.1)
                if proc.poll() is None:
                    code = 130 if self.cancelled.is_set() else 124
                    self._remove(name)
                    proc.kill()
                else:
                    code = proc.returncode
                proc.wait(timeout=5)
                reader.join(timeout=5)
                if reader.is_alive():
                    return 125, 'Output reader did not terminate'
                capture.seek(0)
                output = redact(capture.read().decode('utf-8', errors='replace'))
                if self.cancelled.is_set():
                    code = 130
                if code in (124, 130):
                    output += '\nSandbox timed out or was cancelled'
        except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
            code, output = 125, f'Sandbox error: {type(exc).__name__}'
        finally:
            if proc is not None and proc.poll() is None:
                proc.kill(); proc.wait()
            cleaned = self._remove(name)
            with self._lock:
                self._name = None
        if not cleaned:
            return 125, 'Container cleanup could not be confirmed'
        return code, output

    __call__ = run
