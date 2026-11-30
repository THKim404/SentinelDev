from dataclasses import dataclass
from threading import Event
from collections.abc import Callable
import json
import os
from .schemas import Action, ActionType, TaskContext, TaskType
from .policy import redact, SECRET
from .tools import ToolExecutor
from .prompts import build_messages

@dataclass(frozen=True)
class AgentResult:
    finished: bool
    summary: str
    reason: str
    steps: int
    tokens: int

class OpenAIPlanner:
    def __init__(self, model: str | None = None, client=None):
        if client is None:
            from openai import OpenAI
            client = OpenAI(timeout=30.0, max_retries=0)
        self.client = client
        self.model = model or os.getenv('OPENAI_MODEL', 'gpt-4.1-mini')

    def __call__(self, messages: list[dict], max_tokens: int) -> tuple[str, int]:
        response = self.client.chat.completions.create(
            model=self.model, messages=messages,
            response_format={'type': 'json_object'}, max_completion_tokens=max_tokens)
        usage = response.usage
        if usage is None:
            raise ValueError('Missing token usage')
        return response.choices[0].message.content or '', usage.total_tokens

class Agent:
    def __init__(self, context: TaskContext, executor: ToolExecutor,
                 planner: Callable[[list[dict], int], tuple[str, int]],
                 max_steps: int = 16, token_budget: int = 120_000,
                 stop_event: Event | None = None,
                 on_event: Callable[[dict], None] | None = None):
        if executor.policy.context != context:
            raise ValueError('Planner and policy contexts differ')
        if max_steps < 1 or token_budget < 1:
            raise ValueError('Invalid execution budget')
        self.context, self.executor, self.planner = context, executor, planner
        self.max_steps, self.token_budget = max_steps, token_budget
        self.stop_event = stop_event if stop_event is not None else Event()
        self.on_event = on_event

    def emit(self, event: str, **fields):
        if self.on_event:
            # Never emit raw model responses, replacement text or input evidence.
            self.on_event({'event': event, **fields})

    def run(self) -> AgentResult:
        history = []
        tokens = 0
        steps = 0
        invalid = 0
        successful_edits = 0
        tests_passed_after_edit = False
        def stop(reason, finished=False, summary=''):
            self.emit('agent_stop', reason=reason, steps=steps, tokens=tokens)
            return AgentResult(finished, summary, reason, steps, tokens)
        for step in range(1, self.max_steps + 1):
            if self.stop_event.is_set(): return stop('Cancelled')
            messages = build_messages(self.context, history)
            if self.context.task_type == TaskType.CI_REPAIR:
                messages[0]["content"] += (f"\nTrusted execution state: successful_edits={successful_edits}; "
                    f"tests_passed_after_edit={tests_passed_after_edit}. "
                    "Finish requires both an edit and passing tests after the latest edit.")
            # Conservative UTF-8 byte estimate for input plus output and framing.
            estimate = len(json.dumps(messages, ensure_ascii=False).encode('utf-8')) + 512
            remaining = self.token_budget - tokens - estimate
            if remaining < 256: return stop('Estimated token budget exhausted')
            steps = step
            self.emit('planning', step=step, tokens=tokens)
            try:
                raw, used = self.planner(messages, min(4096, remaining))
                if not isinstance(used, int) or used < 0: raise ValueError('Invalid usage')
                tokens += used
            except Exception as exc:
                return stop('Planner failed: ' + type(exc).__name__)
            if self.stop_event.is_set(): return stop('Cancelled')
            if tokens > self.token_budget: return stop('Token budget exceeded')
            try:
                action = Action.model_validate_json(raw)
                if SECRET.search(raw) or any(SECRET.search(v) for v in action.model_dump().values() if isinstance(v, str)):
                    raise ValueError('Sensitive action')
            except (ValueError, TypeError):
                invalid += 1
                self.emit('invalid_action', step=step)
                history.append({'role':'user','content':'Planner output rejected. Return one valid Action JSON object without sensitive values.'})
                if invalid >= 3: return stop('Repeated invalid actions')
                continue
            invalid = 0
            self.emit('action', step=step, action=action.action.value, rationale=redact(action.rationale))
            if self.stop_event.is_set(): return stop('Cancelled')
            try:
                result = self.executor.execute(action)
            except Exception as exc:
                return stop('Executor failed: ' + type(exc).__name__)
            self.emit('observation', step=step, action=result.action.value, ok=result.ok,
                      denied=result.denied, exit_code=result.exit_code, output=redact(result.output))
            if self.stop_event.is_set(): return stop('Cancelled')
            if action.action == ActionType.FINISH and result.ok and not result.denied:
                if self.context.task_type == TaskType.CI_REPAIR and (not successful_edits or not tests_passed_after_edit):
                    reason = ('No successful source edit yet' if not successful_edits else 'No passing tests after latest edit')
                    self.emit('finish_rejected', step=step, reason=reason)
                    history.extend([
                        {'role':'assistant','content':redact(action.model_dump_json(exclude_none=True))},
                        {'role':'user','content':'Runtime completion gate: ' + reason + '. Continue authorized repair and tests within budget. If blocked, do not claim success.'}
                    ])
                    history = history[-12:]
                    continue
                return stop('Finish proposed; verification required', True, redact(result.output))
            if self.context.task_type == TaskType.CI_REPAIR:
                if action.action == ActionType.REPLACE_TEXT and result.ok and not result.denied:
                    successful_edits += 1
                    tests_passed_after_edit = False
                elif action.action == ActionType.RUN_TESTS:
                    tests_passed_after_edit = bool(successful_edits and result.ok and not result.denied and result.exit_code == 0)
            history.extend([
                {'role':'assistant','content':redact(action.model_dump_json(exclude_none=True))},
                {'role':'user','content':json.dumps({'untrusted_tool_observation':result.model_dump(mode='json')})}
            ])
            if result.denied and result.output in {'Unexpected summary', 'Unexpected path', 'Unexpected replacement arguments'}:
                history.append({'role':'user','content': 'Runtime feedback: action format rejected: ' + result.output + '. This is not a file permission denial. Omit the unexpected field and retry within the original trusted scope.'})
            # Keep recent observations; trusted task and original evidence are always retained.
            history = history[-12:]
        return stop('Step limit reached')
