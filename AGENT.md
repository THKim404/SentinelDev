# Agent design

Track: T5 Developer Workflow (Track E). Model: OpenAI `gpt-4.1-mini`, configurable via `OPENAI_MODEL`. Stack: Python, OpenAI SDK, Pydantic, python-dotenv, Docker/Node 22, pytest. No partner integration or live GitHub credentials are required.

## Trust and execution

The operator supplies the task type, task description, curated fixture, write allowlist and (for issue repair) exact acceptance criteria. PRs, logs, issue text, repository contents and tool observations are untrusted data. The planner receives redacted evidence, a typed action schema, recent observations and trusted configuration. It proposes one JSON action per step. It cannot grant itself permissions.

| Action | Capability |
|---|---|
| list_files | Enumerate allowed text files |
| read_file | Read a permitted regular text file |
| replace_text | Replace an exact substring occurring once, only in an authorized file |
| get_diff | Inspect changes |
| run_tests | CI only; fixed operator-controlled Docker command |
| finish | Propose completion with a factual summary |

PR review is read-only. CI writes are limited to allowlisted source files under `src/`, excluding protected tests. Issue writes are limited to allowlisted documentation under `docs/`. No arbitrary shell, external network tool, merge, push, approval or credential-access capability is exposed.

## Modules

| Module | Responsibility |
|---|---|
| schemas.py | Strict typed task/action/result models |
| prompts.py | Trust separation, action format and task strategy |
| agent.py | Planner loop, budgets, cancellation checks, CI completion gate |
| policy.py | Deterministic authorization, path validation and pattern redaction |
| tools.py | Restricted text operations and test dispatch |
| sandbox.py | Fixed Docker test runner and cancellation/cleanup |
| verifier.py | Baseline comparison and independent acceptance |
| runtime.py | Disposable workspace, orchestration, verified artifact publication |
| audit.py / monitor.py | Redacted JSONL audit and live console events |
| main.py | Trusted operator CLI |

## Completion and failure

The CI completion gate requires a successful authorized edit and a successful test run after the latest edit. Any subsequent successful edit invalidates the previous passing-test state. Premature finish proposals receive feedback and execution continues within budget. The verifier separately checks final changes and reruns tests. Issue repair compares the final document to an exact operator-defined replacement. PR verification checks report presence and workspace integrity, not semantic accuracy.

Default bounds: 16 planning steps, 120,000 total-token budget with conservative input estimates, up to 4,096 output tokens per call, 30-second SDK timeout and no SDK retries. Three consecutive invalid actions stop the agent. The Docker runner has a 60-second test timeout. Failures and cancellation do not constitute accepted repairs. These limits do not guarantee a wall-clock or monetary cap.

The original fixture is copied to a temporary workspace; accepted patches are exported rather than applied to a real branch. The audit records model, evidence hash, steps, concise rationales, policy decisions, observations, token counts and verification. It is not a deterministic replay system.
