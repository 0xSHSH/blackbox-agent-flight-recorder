# BlackBox — 3–4 Minute Demo Script

**Goal:** show the full observable incident lifecycle, ending on "why SigNoz was essential."

| Time | Action | Screen | What to say |
|------|--------|--------|-------------|
| 0:00 | Open Console, run **Healthy run** | BlackBox `/` | "A 3-step research agent. Every step is an OpenTelemetry span." |
| 0:30 | Select **Tool timeout**, click **Inject fault & run** | Timeline turns red, `run.failed` | "I inject a deterministic tool timeout." |
| 1:00 | Open SigNoz → Traces | SigNoz | "Here's the failed trace — the retrieval span is ERROR with the timeout event." |
| 1:20 | SigNoz → Dashboard | SigNoz | "Latency panel spikes, success rate drops, tool errors climb." |
| 1:40 | SigNoz → Alerts | SigNoz | "The Tool Timeout Alert fired and called our webhook." |
| 2:00 | Back to BlackBox → **View incident** | `/incident/[id]` | "The investigation queried SigNoz via MCP and gathered evidence." |
| 2:20 | Read root cause + evidence cards | Incident | "Every claim cites a trace/metric with observed vs threshold values." |
| 2:40 | Show dry-run, click **Approve & replay** | Incident → Compare | "Human approves the safe fix; we replay the exact run." |
| 3:10 | Before/After | `/compare/[id]` | "Same task, now green. Latency down, no errors." |
| 3:30 | Close | Compare footer | "Without SigNoz there's no evidence, no diagnosis, no verified fix." |

## Fallbacks
- **LLM API fails:** leave `OPENAI_API_KEY` empty → deterministic offline LLM. Demo unaffected.
- **SigNoz/MCP unavailable:** investigation falls back to the recorded telemetry snapshot; evidence is still real and cited.
- **Full offline:** `LLM_OFFLINE_MODE=true`, `MCP_ENABLED=false`. Everything runs locally.
- **Pre-recorded evidence:** keep screenshots of the failed trace, dashboard spike and firing alert in `demo/fallback/`.

## Repeatable
`bash demo/reset.sh` before each take. Faults are deterministic — no randomness.
