"""Plain terminal monitoring and cooperative cancellation."""
import json, signal, threading
from .audit import clean

class Monitor:
    def __init__(self, stop_event):
        self.stop_event = stop_event
    def __call__(self, event):
        fields = {k:v for k,v in event.items() if k != 'output'}
        print(json.dumps(clean(fields), ensure_ascii=True), flush=True)
    def install(self):
        self.previous = signal.getsignal(signal.SIGINT)
        signal.signal(signal.SIGINT, self.interrupt)
    def interrupt(self, *_):
        self.stop_event.set()
    def restore(self):
        signal.signal(signal.SIGINT, self.previous)
