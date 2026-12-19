# BlackBox — Windows / WSL2 Runbook (SigNoz via Foundry + MCP)

This is the authoritative, reproduce-it-yourself procedure for running the whole
BlackBox flow on **Windows using WSL2 with native Docker Engine** (the setup the
current SigNoz / Foundry docs recommend — do **not** use Docker Desktop's WSL
backend for this; install the Docker Engine directly inside the WSL2 distro).

All Foundry defaults used below are the current ones:

| Thing              | Value                          |
|--------------------|--------------------------------|
| SigNoz UI          | http://localhost:8080          |
| OTLP gRPC          | localhost:4317                 |
| OTLP HTTP          | localhost:4318                 |
| SigNoz MCP server  | http://localhost:8000/mcp      |
| MCP liveness       | http://localhost:8000/livez    |
| BlackBox API (dev) | http://localhost:8000          |
| BlackBox UI        | http://localhost:3000          |

> Because SigNoz owns host port **8080** and the SigNoz MCP server owns **8000**,
> run the BlackBox **backend directly with uvicorn** for the demo (it binds
> :8000 only when SigNoz MCP is *not* using it — see note in step 6). If you run
> the app via `docker-compose`, it publishes the API on **:8090** instead.

---

## 0. Environment changes required on Windows (do this first)

1. **Enable WSL2** (PowerShell as admin), then reboot:
   ```powershell
   wsl --install -d Ubuntu-24.04
   wsl --set-default-version 2
   ```
2. **Install Docker Engine natively inside the WSL2 distro** (not Docker Desktop):
   ```bash
   # inside the Ubuntu WSL2 shell
   curl -fsSL https://get.docker.com | sh
   sudo usermod -aG docker "$USER"      # then close & reopen the WSL shell
   sudo service docker start            # start the daemon (WSL has no systemd by default)
   docker run --rm hello-world          # verify
   ```
   If you prefer systemd in WSL2, add `[boot]\nsystemd=true` to `/etc/wsl.conf`
   and `wsl --shutdown` from PowerShell once.
3. **Clone the repo inside the WSL2 filesystem** (`~/…`, *not* `/mnt/c/…`) — the
   Linux filesystem is dramatically faster for Docker bind mounts and ClickHouse.
4. **Give WSL2 enough resources.** Create `C:\Users\<you>\.wslconfig`:
   ```ini
   [wsl2]
   memory=8GB
   processors=4
   ```
   Then `wsl --shutdown` and reopen. SigNoz + ClickHouse need ~4GB to be happy.
5. Install prerequisites in WSL2: `python3.12 -venv`, `nodejs 20`, `git`, `curl`,
   `jq`.

---

## 1. Install Foundry (foundryctl)

Follow the official install (https://github.com/SigNoz/foundry). Verify:
```bash
foundryctl version
```

## 2. (Optional) Install the official SigNoz Claude Code plugin

Used to create dashboards/alerts, generate queries, and investigate — all with
the *official* skills, so nothing is hand-fabricated:
```
/plugin marketplace add SigNoz/agent-skills
/plugin install signoz@signoz-skills
```

---

## 3. Deploy SigNoz + MCP with Foundry (generates the real lock + pours/)

```bash
cd blackbox-agent-flight-recorder
foundryctl cast -f casting.yaml         # renders ./pours/ AND writes casting.yaml.lock
git add casting.yaml.lock pours/        # commit the resolved, pinned output
docker compose -f pours/deployment/compose.yaml up -d   # path per Foundry output
```

Health checks:
```bash
docker ps                                        # signoz, clickhouse, signoz-mcp ... Up
curl -fsS localhost:8080/api/v1/version && echo   # SigNoz apiserver up
curl -fsS localhost:8000/livez && echo " MCP OK"  # MCP liveness -> 200
```

Open http://localhost:8080, finish first-run setup.

## 4. Create a SigNoz API key (secret #1)

- **Env var name:** `SIGNOZ_API_KEY`
- **Where to create it:** SigNoz UI → **Settings → API Keys** (Admin only), create a key.
- **Where to put it locally:** paste into `backend/.env` as `SIGNOZ_API_KEY=<key>`
  (copy `backend/.env` from `.env.example` first). Never commit `.env`.

## 5. Choose a webhook secret (secret #2)

- **Env var name:** `ALERT_WEBHOOK_SECRET`
- **Where to create it:** you invent it (e.g. `openssl rand -hex 24`).
- **Where to put it locally:** `backend/.env` as `ALERT_WEBHOOK_SECRET=<value>`,
  AND in the SigNoz notification channel header (step 8) as
  `Authorization: Bearer <value>`.

*(Optional secret #3: `OPENAI_API_KEY` in `backend/.env` for real LLM
explanations. Leave empty to use the built-in deterministic offline LLM.)*

---

## 6. Run BlackBox

```bash
cd backend
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then edit .env (SIGNOZ_API_KEY, ALERT_WEBHOOK_SECRET)

# The app exports OTLP to SigNoz on :4317 and talks MCP on :8000.
# NOTE: SigNoz MCP already owns :8000. Run the BlackBox API on :8000 ONLY if you
# are NOT publishing MCP on the host; otherwise run it on another port:
uvicorn app.main:app --host 0.0.0.0 --port 8001
```
Frontend:
```bash
cd ../frontend
npm ci
NEXT_PUBLIC_API_URL=http://localhost:8001 npm run dev   # http://localhost:3000
```

## 7. Verify telemetry + MCP (real, no mocks)

```bash
cd backend && . .venv/bin/activate
# generate telemetry: run the timeout demo once (writes spans/metrics to SigNoz)
curl -s -X POST localhost:8001/api/runs \
  -H 'content-type: application/json' \
  -d '{"goal":"what is signoz","fault_mode":"tool_timeout"}' | jq

python scripts/verify_mcp.py           # -> MCP CONNECTION TEST: PASS
python scripts/verify_telemetry.py     # -> TELEMETRY PRESENCE TEST: PASS (source=signoz_mcp)
```

## 8. Create the dashboard + alerts with the official skills, wire the webhook

Use the **official agent skills** (or MCP `signoz_create_dashboard` /
`signoz_create_alert`) — do not hand-write the JSON:

- **Dashboard:** ask the *creating dashboards* skill to build the panels listed
  in `signoz/dashboards/agent_reliability_command_center.json` (that file is the
  panel **spec**), then export the resulting real dashboard JSON back into that
  folder.
- **Alerts:** ask the *creating alerts* skill to create the rules specified in
  `signoz/alerts/*.yaml` (threshold on `blackbox.tool.duration` p95, grouped by
  `run_id`), then export the real rule definitions.
- **Notification channel → webhook:** SigNoz UI → Settings → Notification
  Channels → Webhook:
  - URL: `http://<host-ip>:8001/api/alerts/signoz`
  - Header: `Authorization: Bearer <ALERT_WEBHOOK_SECRET>`
  - Ensure `run_id` and `fault_type` are propagated as alert labels.

Test the authenticated webhook + dedup:
```bash
ALERT_WEBHOOK_SECRET=<value> BLACKBOX_API_URL=http://localhost:8001 \
  python scripts/test_alert_webhook.py     # -> ALERT WEBHOOK TEST: PASS
```

## 9. Prove the full loop

```bash
# Timeout demo (end-to-end): failing run -> alert -> webhook -> incident ->
# MCP investigation -> diagnosis -> approve -> replay -> recovery
bash demo/run_demo.sh          # or drive it from the UI at http://localhost:3000
```
Confirm in SigNoz (screenshots): the failing trace with the TimeoutError span
event, the metric breach on the dashboard, the alert transition to firing, and
(after replay) the recovery back to success.

---

## What proves "real" (per submission rules)

- Evidence rows persisted with `source = "signoz_mcp"` (not `local_snapshot`).
- `verify_mcp.py` and `verify_telemetry.py` exit 0 against the live stack.
- `casting.yaml.lock` present and generated by `foundryctl cast` (pinned digests).
- Alert visible as *firing* in SigNoz; webhook delivery creates exactly one
  incident (dedup proven by `test_alert_webhook.py`).
