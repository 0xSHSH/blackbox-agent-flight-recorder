# BlackBox · AI Agent Flight Recorder

[![CI](https://github.com/0xSHSH/blackbox-agent-flight-recorder/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/0xSHSH/blackbox-agent-flight-recorder/actions/workflows/ci.yml) · [Quick start](#quick-start) · [Incident walkthrough](#incident-walkthrough) · [SigNoz setup](#connect-signoz) · [API](#api-reference)

**What caused an agent to fail, and did the proposed change fix it?** BlackBox runs a research agent through planning, retrieval and synthesis. Inject a tool timeout or a planner loop, inspect the evidence, then decide whether to replay the same goal with a one-run configuration change.

Built for **Agents of SigNoz · Track 1 — AI & Agent Observability**.

![BlackBox console with the tool timeout scenario selected, a failed run and the event timeline](docs/images/console.png)

## Quick start

The local demo uses a bundled knowledge base, deterministic responses and a local evidence snapshot. You can try the full approval and replay flow without an OpenAI key or a SigNoz installation.

### Option A · Docker Compose

Use Git, Docker with Compose v2 and a shell. Clone the private repository with an account that has access.

```bash
git clone https://github.com/0xSHSH/blackbox-agent-flight-recorder.git
cd blackbox-agent-flight-recorder
cp .env.example .env
```

In the new `.env`, change these two settings for the local demo.

```dotenv
LLM_OFFLINE_MODE=true
MCP_ENABLED=false
```

```bash
docker compose up -d --build
docker compose ps
curl -fsS http://127.0.0.1:8090/health
```

Open the [console](http://127.0.0.1:3000) or [interactive API docs](http://127.0.0.1:8090/docs). Compose starts the frontend and API. SQLite persists in the `blackbox-data` volume. Use `docker compose down` to stop the services.

### Option B · Local development

Use Python 3.11, Node.js 20 and npm, matching CI. From the project root, run the API in one terminal. The following examples use Bash.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
cd backend
LLM_OFFLINE_MODE=true MCP_ENABLED=false python -m uvicorn app.main:app --host 127.0.0.1 --port 8090
```

In a second terminal, start the console from the project root.

```bash
cd frontend
npm ci
npm run dev
```

Open [127.0.0.1:3000](http://127.0.0.1:3000). Local Uvicorn reads environment variables and a `.env` in its working directory. Compose reads the root `.env`. On Windows, see the [WSL2 notes](docs/WINDOWS_WSL2_RUNBOOK.md) for host setup.

## Incident walkthrough

1. Keep the sample research goal. Choose **Healthy run** and click **Run agent** to establish a baseline.
2. Choose **Tool timeout** and click **Inject fault & run**. The expected failure is a `TimeoutError`. Follow the timeline and open **View incident**.
3. Compare the observed value with its threshold. Check the source on each evidence card and read the proposed patch in **Dry-run preview**.
4. Choose **Approve & replay** to run the original goal again, or **Reject** to leave it unapplied. The comparison page shows both run IDs, duration, errors and iteration counts.

| Scenario | What happens | Approved replay |
|---|---|---|
| Healthy run | The planner retrieves documents and produces a summary. | No incident or patch is needed. |
| Tool timeout | The retrieval step exceeds the default 2,000 ms budget. | Disable the injected timeout and use the local knowledge base. |
| Agent loop | The planner repeatedly retrieves documents and exceeds the default limit of two iterations. | Disable the loop fault and set the iteration limit to two. |

### Inspect the decision

The screenshots use **local snapshot mode**. The timeout example uses elapsed run time as a proxy for tool duration. In a live investigation, inspect the corresponding trace to isolate the tool span. BlackBox sets confidence to 95% when a value exceeds its threshold and 60% otherwise.

| Tool timeout | Agent loop |
|:---:|:---:|
| [![Timeout evidence and proposed fallback](docs/images/timeout.png)](docs/images/timeout.png) | [![Three planner iterations against a limit of two](docs/images/loop.png)](docs/images/loop.png) |

### Verify the replay

![Failed and replayed runs with error, latency and iteration changes](docs/images/replay.png)

In the pictured demo, the failed request took 3,006 ms. The replay completed in 52 ms with no error. A green **Recovered** badge means the replay finished successfully. The patch applies only to the new run. It does not modify another agent, deploy code or change global settings. Timings vary by machine.

<details>
<summary><strong>Run the scripted demo from a terminal</strong></summary>

Use a disposable database. **Both commands below erase the current demo database.** The script resets it first, creates a baseline and a timeout, then approves the sample proposal automatically.

```bash
make demo
# To clear the demo again
make reset
```

The script needs Bash, curl and Python 3. Override the API location with `make demo BASE=http://127.0.0.1:8090`. See the [demo driver](demo/run_demo.sh).

</details>

## How it works

```mermaid
flowchart LR
    UI[Next.js console] -->|HTTP| API[FastAPI]
    API -->|SSE timeline| UI
    API --> A[Research agent]
    A --> O[OpenTelemetry]
    O --> C[OTLP collector]
    C --> S[SigNoz]
    S -->|Alert webhook| API
    API --> I[Investigation]
    I -->|Live queries| M[SigNoz MCP]
    M --> S
    I -->|Fallback| DB[(SQLite)]
    API --> DB
    I --> P[Proposed patch]
    P -->|Human approval| R[Replay]
    R --> A
```

The demo creates an incident directly when an injected fault fails. A separate webhook accepts SigNoz alerts. The investigation checks evidence against deterministic rules, then adds an explanation. The agent, incident and replay records persist in SQLite. Timeline events are transient and use an in-process event bus, so run a single API worker for the demo.

## Connect SigNoz

| Component | Host address | Purpose |
|---|---|---|
| BlackBox console | `127.0.0.1:3000` | Run scenarios and review incidents |
| BlackBox API | `127.0.0.1:8090` | HTTP API and server-sent events |
| SigNoz | `localhost:8080` | Dashboards, traces and alert rules |
| OTLP collector | `localhost:4317` | Receive gRPC telemetry |
| SigNoz MCP | `localhost:8000/mcp` | Query live evidence |

1. Deploy SigNoz and its MCP server separately. Review the [Foundry configuration](casting.yaml) against your installed version. The supplied [lock file](casting.yaml.lock) contains instructions only. Generate the actual lock on the deployment host.
2. Configure `SIGNOZ_API_KEY` and set `MCP_ENABLED=true`. Keep the LLM offline if desired. Compose uses `host.docker.internal` to reach the host. Recreate the API after changing its environment.
3. Import the [dashboard](signoz/dashboards/agent_reliability_command_center.json) and review the [four alert definitions](signoz/alerts) for compatibility. For webhook delivery use a network-reachable BlackBox URL ending in `/api/alerts/signoz`, include a `run_id` label and configure `ALERT_WEBHOOK_SECRET` on both sides. The receiver accepts a bearer token or an `X-BlackBox-Token` header.
4. Run a scenario. From `backend/` with the virtual environment active and the SigNoz credentials available, verify the connection and trace ingestion.

```bash
python scripts/verify_mcp.py
python scripts/verify_telemetry.py
```

**Check the source field.** `signoz_mcp` identifies live results. `local_snapshot` appears when MCP is disabled, unreachable or returns no usable evidence. In local mode the SDK may log OTLP connection retries if no collector is listening. A successful local replay alone cannot confirm SigNoz ingestion.

## API reference

Send a single request without clearing the database.

```bash
curl -fsS http://127.0.0.1:8090/api/runs \
  -H 'Content-Type: application/json' \
  -d '{"goal":"How does SigNoz use OpenTelemetry?","fault_mode":"agent_loop"}'
```

Use the returned `incident_id` to fetch the evidence. The incident response includes `proposal.id`, which identifies the decision to approve or reject.

| Method | Endpoint | Result |
|---|---|---|
| POST | `/api/runs` | Run a goal with a null fault, `tool_timeout` or `agent_loop` |
| GET | `/api/runs/{run_id}` | Inspect status, trace ID and timing |
| GET | `/api/stream` | Subscribe to live events |
| GET | `/api/incidents/{incident_id}` | Review evidence, diagnosis and proposal |
| POST | `/api/remediations/{proposal_id}/approve` | Apply once and replay with a body such as `{"actor":"demo"}` |
| POST | `/api/remediations/{proposal_id}/reject` | Decline the proposal with the same actor format |
| GET | `/api/incidents/{incident_id}/comparison` | Retrieve before and after measurements |

## Development and testing

Run these checks from the repository root with the Python environment active and frontend dependencies installed.

```bash
make test
cd frontend
npx tsc --noEmit
npm run lint
npm run build
```

The [CI workflow](.github/workflows/ci.yml) runs the backend suite, TypeScript checks, lint and the production build. The [telemetry test](backend/tests/telemetry/test_signoz_presence.py) checks span names and GenAI attributes in memory. Use the live checks above for external ingestion.

| Code | Responsibility |
|---|---|
| [Agent](backend/app/agent) and [faults](backend/app/faults) | Planning, retrieval, synthesis and controlled failures |
| [Investigation](backend/app/investigation) | MCP transport, snapshot fallback, rules and evidence |
| [Remediation](backend/app/remediation) and [replay](backend/app/replay) | Proposed patches, approval, audit records and comparisons |
| [Telemetry](backend/app/telemetry) | OpenTelemetry instrumentation and [signal model](docs/telemetry_model.md) |
| [Frontend](frontend/app) | Next.js console, incident detail and comparison views |

## Safety and scope

Use synthetic goals and keep the demo on a trusted local network. SQLite stores goals and result summaries. The webhook secret protects only the alert endpoint. The demo API has no general user authentication, and an actor name does not verify identity. Keep keys out of Git. Before exposing the service, review access controls, CORS, data retention and dependency updates.

## Credits and license

The original team used Claude for scaffolding, documentation and planning. Codex assisted with this README, local demo checks, screenshots and integration fixes. See the [MIT license](LICENSE).


---

If you found this repository useful, you can support [Shanmukh Sharma’s open-source work](https://buymeacoffee.com/shanmukhsharma).

[![Buy me a coffee](https://img.shields.io/badge/Buy_me_a_coffee-FFDD00?style=flat-square&logo=buymeacoffee&logoColor=000000)](https://buymeacoffee.com/shanmukhsharma)
