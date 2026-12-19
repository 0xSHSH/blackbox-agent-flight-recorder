# Pre-Event Blog Draft (Warm-Up Prize)

> IMPORTANT: This blog must be based on a **throwaway, unrelated experiment** with SigNoz — NOT the BlackBox project — so it does not violate the rule that project implementation begins only when the hackathon starts. Use an official SigNoz sample app or a tiny standalone script.

## Five narrow topic candidates
1. Self-hosting SigNoz with Docker in 15 minutes and sending my first trace from a 30-line Python script.
2. What the SigNoz Query Builder actually does: recreating a p95 latency panel without writing PromQL.
3. Correlating a log to its trace in SigNoz — the one feature that changed how I debug.
4. Instrumenting a toy FastAPI app with OpenTelemetry and reading the span tree in SigNoz.
5. Setting up my first SigNoz alert and watching it fire from a deliberately slow endpoint.

## Best topic (recommended)
**"Instrumenting a toy FastAPI app with OpenTelemetry and reading the span tree in SigNoz."** It is hands-on, narrow, screenshot-friendly, and builds exactly the muscle needed for the hackathon — without touching the actual project.

## Hands-on experiment (throwaway)
- A ~40-line FastAPI app with two endpoints (`/fast`, `/slow`) and one outbound `httpx` call.
- Auto-instrument with `opentelemetry-instrument`; export OTLP to a locally self-hosted SigNoz.
- Generate load with `curl` in a loop; observe the span tree and latency.

## Commands / config to verify (record real output)
```bash
# Self-host SigNoz (VERIFY AGAINST CURRENT OFFICIAL DOCUMENTATION)
git clone -b main https://github.com/SigNoz/signoz.git
cd signoz/deploy && docker compose up -d

# Toy app
pip install fastapi uvicorn httpx opentelemetry-distro opentelemetry-exporter-otlp
opentelemetry-bootstrap -a install
OTEL_SERVICE_NAME=toy-api \
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317 \
opentelemetry-instrument uvicorn app:app
```

## Screenshots to capture
- SigNoz Services list showing `toy-api`.
- A trace with the outbound `httpx` child span.
- The latency chart for `/slow` vs `/fast`.
- (Bonus) An alert firing on `/slow`.

## 1000–1500 word outline
1. **Hook (non-generic):** "I always treated tracing as something Big Companies did. One evening and one 40-line app later, I could see every millisecond my API spent — for free, self-hosted."
2. **Why I tried SigNoz:** OpenTelemetry-native, open source, one place for traces/metrics/logs.
3. **Setup reality:** what worked, what took a second try (be honest about Docker on my machine).
4. **First trace:** the moment the span tree appeared; what the parent/child structure told me.
5. **Query Builder:** recreating a p95 panel by clicking, not by writing query syntax.
6. **Trace ↔ log correlation:** jumping from a slow span to its logs.
7. **One alert:** threshold on `/slow`, watching it fire.
8. **Lessons learned:** three concrete things I got wrong and fixed.
9. **What's next:** "Next week I'm putting this to work on something much more ambitious." (No project details.)

## Non-generic hook
Lead with a specific, small, real moment (the first span tree appearing) — not "Observability is important in today's fast-paced world."

## Lessons-learned section (fill with real notes)
- TODO: the actual Docker gotcha you hit.
- TODO: the Query Builder setting that confused you.
- TODO: the OTLP endpoint/port detail you had to look up.

## Accuracy checklist
- [ ] Every command was actually run and produced the shown output.
- [ ] Screenshots are from my own instance.
- [ ] No BlackBox / project-specific code or design is referenced.
- [ ] SigNoz version and setup steps verified against current official docs.
- [ ] Published on Medium, Dev.to or Substack (a LinkedIn post is not a blog).
