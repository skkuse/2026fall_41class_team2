#!/usr/bin/env bash
# 로컬 DB에 졸업 규칙·학교 지식을 싣고(실제 학교·학과 홈페이지 수집 포함) 시연 계정을 만든다.
# 사용: supabase start && docker compose up -d 한 뒤  backend/scripts/setup_local_data.sh [--reset]
set -euo pipefail
cd "$(dirname "$0")/.."
if [ "${1:-}" = "--reset" ]; then (cd .. && supabase db reset); fi
export DATABASE_URL_PIPELINE=${DATABASE_URL_PIPELINE:-postgresql://pipeline_rw:pipeline_rw_local@127.0.0.1:54322/postgres}
run() { uv run python -m skkey.pipeline "$@"; }
run load-rules && run embed-interests && run links-check
run crawl --group=semester --semester "${SEMESTER:-2027-1}"
run crawl --group=frequent
run process && run postings-close && run retention
uv run python scripts/seed_demo.py
run academic-tasks && run cards && run metrics
echo "완료: http://localhost:5173 에서 demo@g.skku.edu 로 로그인 (코드는 http://127.0.0.1:54324)"
