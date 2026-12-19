#!/usr/bin/env bash
set -euo pipefail
curl -s -X POST "${BASE:-http://127.0.0.1:8090}/api/demo/reset" | python3 -m json.tool
