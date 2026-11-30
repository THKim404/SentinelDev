"""Bounded, redacted JSONL event journal."""
import json, os, threading
from datetime import datetime, timezone
from .policy import redact

def clean(value):
    if isinstance(value, str):
        key = os.getenv('OPENAI_API_KEY')
        if key: value = value.replace(key, '[REDACTED]')
        return redact(value)
    if isinstance(value, dict): return {clean(k): clean(v) for k,v in value.items()}
    if isinstance(value, (list, tuple)): return [clean(v) for v in value]
    return value

class AuditLog:
    def __init__(self, path):
        self.file = path.open('x', encoding='utf-8')
        self.lock = threading.Lock()
        self.seq = 0
    def __call__(self, event):
        with self.lock:
            self.seq += 1
            self.file.write(json.dumps(clean({**event, 'seq':self.seq, 'timestamp':datetime.now(timezone.utc).isoformat()}), ensure_ascii=True)+'\n')
            self.file.flush()
    def close(self): self.file.close()
