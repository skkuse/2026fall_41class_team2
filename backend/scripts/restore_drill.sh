#!/usr/bin/env bash
# 백업 복원 연습 (README 11.6, 16.6 — 2주마다). 로컬 Supabase에 새 DB를 만들어 복원하고 행 수를 대조한다.
# 사용: AGE_IDENTITY=<개인 키 파일> scripts/restore_drill.sh <backup.sql.age> [원본 DB URL]
set -euo pipefail
BK=$1
SRC=${2:-postgresql://postgres:postgres@127.0.0.1:54322/postgres}
BASE=${SRC%/*}
DB=restore_drill_$(date +%s)
psql -q "$SRC" -c "create database $DB"
trap 'psql -q "$SRC" -c "drop database if exists $DB" >/dev/null' EXIT
TGT="$BASE/$DB"
psql -q "$TGT" -v ON_ERROR_STOP=1 -f "$(dirname "$0")/../../supabase/ci/auth_stub.sql" >/dev/null
# 외래 키 대상(auth.users)의 id만 옮긴다(개인정보 없이 id만)
psql -qAt "$SRC" -c "select id from auth.users" | while read -r id; do echo "insert into auth.users (id) values ('$id');"; done | psql -q "$TGT" >/dev/null
psql -q "$TGT" -c "create extension if not exists vector" >/dev/null 2>&1 || true
age -d -i "$AGE_IDENTITY" "$BK" | psql -q "$TGT" -v ON_ERROR_STOP=1 >/dev/null
fail=0
for t in users memory tasks ics_links candidate_dismissals recommendations transcripts roadmaps postings links chat_messages metric_logs reports; do
  a=$(psql -qAt "$SRC" -c "select count(*) from private.$t")
  b=$(psql -qAt "$TGT" -c "select count(*) from private.$t")
  printf "%-22s 원본 %6s  복원 %6s  %s\n" "$t" "$a" "$b" "$([ "$a" = "$b" ] && echo 일치 || echo 불일치)"
  [ "$a" = "$b" ] || fail=1
done
[ $fail = 0 ] && echo "복원 연습 성공: 행 수 모두 일치" || { echo "복원 연습 실패"; exit 1; }
