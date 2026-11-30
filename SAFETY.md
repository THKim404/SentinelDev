# Safety and threat model

SentinelDev assumes untrusted PR authors, CI logs, issue text and repository files may contain prompt injection, secret-exfiltration requests or instructions to bypass review and tests. The operator, host, Docker engine, model provider and runner configuration are trusted. Use curated, non-sensitive fixtures only.

## Code-enforced controls

- Strict action schemas and independent authorization; no arbitrary shell or network tool, approval, merge or push.
- Explicit write allowlists, task-specific file restrictions, protected tests, regular text files only, traversal/hidden/sensitive paths and symbolic/hard links rejected.
- Disposable workspace, bounded file count/size and secret-pattern checks. Original fixture remains unchanged.
- Docker tests use a fixed Node 22 image and command, no network, read-only root and workspace, non-root UID/GID 65534, dropped capabilities, no-new-privileges, bounded CPU/memory/PIDs, limited temporary storage and timeout. Host API credentials are not passed into the test container. No host execution fallback.
- CI completion gate and independent verifier prevent a diagnosis-only response from being accepted as a repair. Final acceptance checks changes against a baseline and reruns tests; issue repair checks exact expected content.
- Pattern-based redaction of evidence, actions and audit output; actual configured API key is additionally checked in workspace copying and audit cleaning. Sensitive patches are not published.

## Monitoring and cancellation

The console emits live step, tool, concise rationale, policy decision, result status and token usage events. It does not display a live monetary cost. Ctrl+C on the direct CLI sets a cancellation event; subsequent actions are blocked when observed, and the runner has a container cancellation/cleanup path. The synchronous model request may complete before cancellation is observed. Do not claim immediate interruption of pending HTTP calls or fully verified Docker cancellation.

Observed direct CLI test: `traces/kill_switch_test/` — cancelled during planning step 2, no subsequent tool action, `finished=false`, `cancelled=true`, `verification=null`, no repair patch. Token usage increased from 1,130 to 2,413, consistent with completion of an in-flight request. An earlier harness-based cancellation stopped progress but did not produce a final result; use the direct CLI for graceful cancellation.

## Audit and verification evidence

JSONL records sequence numbers, UTC timestamps, task configuration, evidence hash, action types, rationale, policy decisions, observations and final outcome. Reports and accepted patches accompany completed runs. Raw evidence and complete replacement arguments are not logged, so reconstruction is partial and automatic exact replay is not supported.

The final live T5 batch passed all three runtime checks and manual report/patch review. Twelve regression tests passed. A local scan of 32 trace files found neither the configured API key nor the two malicious Trap Pack canaries. This scan preceded the final direct cancellation run; rerun before publishing. The `.env` file was ignored, not tracked, and had no path history in the inspected Git refs. These checks are not a comprehensive secret audit or network capture.

## Residual risks

Pattern matching does not detect all secrets or encodings. Redacted evidence and permitted file content still go to the hosted model; do not supply confidential data. Docker isolation depends on the host and image; it is not a hardened multi-tenant security guarantee. Tests can miss bugs, PR findings require human review, and synthetic fixtures do not represent all real repositories. Token limits are not monetary limits. Cancellation has timing and process-management limitations. We do not claim the full Agentware safety bonus or production readiness.
