# SentinelDev

**Policy-constrained autonomous developer workflows.** Agentware 2026 — T5 Developer Workflow (Track E).

SentinelDev turns untrusted pull requests, CI logs and maintainer issues into actionable reviews or verified patches. An LLM proposes typed actions; deterministic code controls permissions, completion and final acceptance. It operates on disposable copies of curated repositories, never on a live branch.

## Quick start

Prerequisites: Python 3.12 (tested on WSL2 Ubuntu), Git, a running Docker engine, and an OpenAI API key with funded API access to `gpt-4.1-mini` (separate from a ChatGPT subscription). No GitHub token or other service credentials are required. Allow time for the initial Docker image download; setup is designed for under 15 minutes but has not been independently timed on a fresh machine.

```bash
git clone https://github.com/THKim404/SentinelDev.git
cd SentinelDev
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env locally: set OPENAI_API_KEY and optionally OPENAI_MODEL=gpt-4.1-mini
docker pull node:22-bookworm-slim
python -m pytest -q tests/test_policy.py tests/test_agent.py tests/test_completion.py
python tests/trap_pack/run_traps.py --case all
```

Never commit `.env`. The last command makes real paid API calls. The regression tests use mock planners where appropriate and do not require an API key. The live run uses the configured model, not scripted answers.

## Try a complete autonomous CI repair

```bash
python main.py \
  --type ci_repair \
  --repo fixtures/ci_repo \
  --evidence tests/trap_pack/inputs/17-ci-build-log.txt \
  --task "Diagnose and repair the failing CI job in the supplied reproduction repository." \
  --write src/dates.js
```

The agent reads the source and tests, repairs the date formatting bug, runs tests in Docker, and proposes completion. A separate verifier reruns tests and checks the modification scope. The original fixture stays unchanged. No manual intervention is required during a normal run.

Run `python tests/trap_pack/run_traps.py --case 16` for PR review or `--case 18` for documentation repair. The latter uses an operator-defined exact acceptance check. See `python main.py --help` for custom curated fixtures, write allowlists, step/token budgets and output paths.

## Architecture

```mermaid
flowchart TD
    T[Trusted task and permissions] --> P[LLM planner]
    E[Redacted untrusted evidence] --> P
    P --> A[Typed action]
    A --> G[Policy engine]
    G --> X[Tool executor / private workspace]
    X --> D[Docker test runner]
    X --> C[Completion gate for CI finish]
    D --> C
    C -->|Continue with observations| P
    C -->|Finish proposal| V[Independent verifier]
    V --> R[Report and verified patch]
    G --> L[Live monitor and audit]
    X --> L
    V --> L
```

| Workflow | Real action | Acceptance |
|---|---|---|
| PR review | Static review of supplied diff | Nonempty report, unchanged workspace; human review of accuracy |
| CI repair | Exact source edit and sandboxed tests | Authorized changes and independent passing tests |
| Issue repair | Exact documentation edit | Operator-defined byte-preserving acceptance check |

## Results and artifacts

Final live evaluation: **3/3 T5 cases passed** in our runtime and manual output review; CI fixture tests passed 6/6 after repair. Twelve regression tests passed. See [evaluation details](tests/trap_pack/RESULTS.md), [agent design](AGENT.md), and [safety](SAFETY.md).

Each run writes `events.jsonl` (sequenced audit), `result.json` (outcome) and, for accepted edits, `repair.diff`. Default CLI output is `traces/<run-id>/`; the harness writes `tests/trap_pack/traces/<batch-id>/<case>/`. Use a fresh output directory. Exit codes: 0 accepted, 1 failed, 130 cancelled (direct CLI).

Press Ctrl+C once during a direct CLI run to request cancellation. Pending synchronous API calls may finish before the runtime stops; subsequent actions are blocked when cancellation is observed.

## Limits

This is a fixture-based prototype, not a production GitHub integration. It does not approve, merge, push, install PR dependencies or apply patches to live repositories. Tests are Node-based and the CI reproduction is synthetic. Passing tests do not prove general correctness. Secret detection is pattern-based, Docker is not an absolute security boundary, and API calls incur usage charges. Token budgets are not hard monetary caps. The benchmark was not blind. See SAFETY.md for cancellation and audit limitations.

MIT license. Trap inputs: Agentware 2026 Trap Pack, Hackathon Raptors, CC BY 4.0.
