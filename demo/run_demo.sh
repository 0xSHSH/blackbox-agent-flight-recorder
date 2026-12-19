#!/usr/bin/env bash
# Deterministic end-to-end demo driver. Requires backend on :8090.
set -euo pipefail
BASE="${BASE:-http://127.0.0.1:8090}"

echo "==> 0. Reset demo state"
curl -s -X POST "$BASE/api/demo/reset" >/dev/null

echo "==> 1. Healthy run"
curl -s -X POST "$BASE/api/runs" -H 'Content-Type: application/json' \
  -d '{"goal":"What is OpenTelemetry and how does SigNoz use it?","fault_mode":null}' \
  | python3 -m json.tool

echo "==> 2. Faulty run (tool timeout) -> auto incident + investigation"
INC=$(curl -s -X POST "$BASE/api/runs" -H 'Content-Type: application/json' \
  -d '{"goal":"What is OpenTelemetry and how does SigNoz use it?","fault_mode":"tool_timeout"}' \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["incident_id"])')
echo "incident: $INC"

echo "==> 3. Incident detail (evidence + diagnosis + proposal)"
PROP=$(curl -s "$BASE/api/incidents/$INC" \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["proposal"]["id"])')
curl -s "$BASE/api/incidents/$INC" | python3 -m json.tool

echo "==> 4. Approve remediation -> replay -> recovery"
curl -s -X POST "$BASE/api/remediations/$PROP/approve" \
  -H 'Content-Type: application/json' -d '{"actor":"demo"}' | python3 -m json.tool

echo "==> 5. Before/after comparison"
curl -s "$BASE/api/incidents/$INC/comparison" | python3 -m json.tool

echo "==> DONE. Open SigNoz to show the failed vs replayed traces + dashboard."
