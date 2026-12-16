#!/usr/bin/env bash
# Schemathesis로 OpenAPI 명세 대비 API 동작을 검사한다 (README 4.3, 13 0단계). 위반 0건이어야 한다.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT=${PORT:-8011}
export APP_ENV=test LLM_MODE=fake AGENT_MODE=${AGENT_MODE:-fake} ADMIN_EMAILS=st-admin@g.skku.edu
uv run uvicorn skkey.main:app --port "$PORT" --log-level warning &
PID=$!
trap 'kill $PID 2>/dev/null || true' EXIT
for i in $(seq 1 40); do curl -sf "http://127.0.0.1:$PORT/health" >/dev/null && break; sleep 0.5; done
BASE="http://127.0.0.1:$PORT/api/v1"
STUDENT=$(uv run python scripts/test_token.py "st-student-$RANDOM@g.skku.edu" --onboard "$BASE")
ADMIN=$(uv run python scripts/test_token.py st-admin@g.skku.edu --onboard "$BASE")
COMMON=(--checks all --max-examples "${MAX_EXAMPLES:-30}" --seed 41 --request-timeout 15
        --exclude-operation-id delete_me_api_v1_me_delete --suppress-health-check all
        --report junit --report-dir schemathesis-report)
echo "== 학생 토큰"
uv run schemathesis run "$BASE/openapi.json" -H "Authorization: Bearer $STUDENT" "${COMMON[@]}"
echo "== 운영자 토큰"
uv run schemathesis run "$BASE/openapi.json" -H "Authorization: Bearer $ADMIN" --include-path-regex '/admin/' "${COMMON[@]}"
