# BlackBox — AI Agent Flight Recorder · Submission

**Track:** AI & Agent Observability

**Tagline:** A flight recorder for AI agents that detects, investigates and heals agent failures using OpenTelemetry and the SigNoz MCP server.

---

## 100-word description

BlackBox is a flight recorder for AI agents. It runs a fully-instrumented research agent, then deliberately injects controlled faults — a tool timeout or an agent loop. Every step emits OpenTelemetry traces, metrics and logs to SigNoz, where dashboards show the degradation and an alert fires. The alert launches an investigation that queries SigNoz through the MCP server, gathers evidence, and produces a root cause that cites real traces and metrics. A human approves a safe remediation, BlackBox replays the failed run with the fix, and a before/after view proves recovery. SigNoz is the operational brain, not a side dashboard.

## 250-word description

AI agents chain LLM calls, retrieval and tool invocations autonomously. When a tool times out, the agent loops, or costs spike, teams are flying blind — you can't debug what you can't see. BlackBox makes the entire failure-and-recovery lifecycle observable and, crucially, uses SigNoz as the reasoning engine rather than a passive dashboard.

A three-step research agent (plan → retrieve → synthesize) is instrumented with OpenTelemetry using the official GenAI semantic conventions (`gen_ai.*`) plus a clearly-namespaced `blackbox.*` set for run, incident and replay correlation. A deterministic fault-injection service reproduces two failure modes exactly, with no randomness, so the demo is bulletproof.

When a run fails, SigNoz metrics breach a threshold and an alert calls a webhook. The investigation engine then queries SigNoz through the MCP server (`signoz_search_traces`, `signoz_query_metrics`, `signoz_search_logs`), gathers correlated evidence, and runs deterministic detectors. Only after facts are established does an LLM *explain* them — it can never invent a root cause. Every diagnosis separates observed facts, deterministic conclusion, LLM explanation and proposed action, each citing observed-vs-threshold values.

Remediation is safety-gated: dry-run preview, human approval, idempotency, audit log, and a blast radius of a single replay run. BlackBox then replays the failed task with the fix and shows measurable before/after improvement.

It runs fully offline (deterministic LLM + telemetry-snapshot fallback), is reproducible via Foundry (`casting.yaml` + lockfile), and ships with tests — including one that fails the build if the workflow is not observable in telemetry.

## Problem statement

AI agents fail in ways traditional monitoring can't explain: tool timeouts, infinite loops, token spikes, invalid output. Engineers lack an evidence-based way to detect, diagnose and safely recover from these failures.

## Solution statement

An end-to-end observable incident lifecycle where SigNoz — via traces, metrics, logs, dashboards, alerts and the MCP server — detects the incident, supplies the evidence for an automated diagnosis, and verifies recovery after a human-approved replay.

## How SigNoz is used

- **Traces:** full span tree per run, including the failed retrieval span and injected-fault events.
- **Metrics:** agent/tool latency, failure counts, loop iterations, token usage, MTTD/MTTR.
- **Logs:** structured incident events correlated by `trace_id`/`run_id`.
- **Dashboards:** the "Agent Reliability Command Center" pack.
- **Alerts:** tool timeout, agent loop, run failure, token spike — the alert launches the investigation.
- **MCP server:** the investigation engine's evidence source; the diagnosis is impossible without it.
- **Foundry:** installs SigNoz + MCP; `casting.yaml` / `casting.yaml.lock` make it reproducible.

## Technical implementation

Python 3.11 · FastAPI · SQLAlchemy · SSE backend; Next.js 14 · TypeScript · Tailwind frontend; OpenTelemetry SDK + Collector; SQLite; single LLM provider with a deterministic offline fallback. See `README.md` and `docs/`.

## Innovation

The novel move is using the SigNoz MCP server as an agent's *investigation substrate*: an agent reads its own telemetry to explain and heal another agent's failure, with every claim grounded in real SigNoz data.

## Real-world impact

Faster MTTR for AI systems, evidence-based (non-hallucinated) root causes, and a safe, auditable remediation loop — a pattern any team running production agents can adopt.

## Future roadmap

Live MCP transport auto-wiring · additional fault modes (token spike, invalid structured output) · multi-agent trace correlation · SLO / error-budget dashboard pack.

## AI-assistant disclosure

AI assistants (Claude) were used for boilerplate scaffolding, documentation drafting and strategic planning. All architecture, telemetry design and integration logic were authored and reviewed by the team.

## Reproducibility & verification

- **Deploy:** SigNoz + the SigNoz MCP server are installed via Foundry
  (`casting.yaml`, official `v1alpha1` schema, `mcp.spec.enabled: true`). The
  pinned `casting.yaml.lock` is generated on the host by `foundryctl cast`.
- **Windows/WSL2:** step-by-step in `docs/WINDOWS_WSL2_RUNBOOK.md` (native Docker
  Engine inside WSL2; SigNoz UI :8080, OTLP :4317/:4318, MCP :8000/mcp + /livez).
- **Live proof scripts** (`backend/scripts/`), all exit non-zero on failure:
  - `verify_mcp.py` — MCP handshake + `tools/list` includes the required
    `signoz_*` tools.
  - `verify_telemetry.py` — confirms BlackBox telemetry is queryable in SigNoz
    **through MCP** (`source = signoz_mcp`, not `local_snapshot`).
  - `test_alert_webhook.py` — authenticated webhook (Bearer secret) + one
    deduplicated incident per alert.
- **Tests:** `pytest` (backend, incl. MCP-path + webhook auth/dedup + telemetry
  span assertions) and `next build` (frontend type-check + lint + build).

## GitHub description

BlackBox — AI Agent Flight Recorder: an OpenTelemetry-instrumented agent that detects, investigates (via SigNoz MCP) and safely heals its own failures, with evidence-cited diagnoses and verified before/after replay.

## Demo-video description

A 3–4 minute walkthrough: a healthy agent run, a deterministic tool-timeout injection, the failure in SigNoz (trace + dashboard + alert), an MCP-powered investigation with cited evidence, a human-approved remediation, a replay, and a before/after view proving recovery — ending on why SigNoz was essential.
