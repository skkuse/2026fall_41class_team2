#!/bin/sh
# docker compose의 migrate 서비스. supabase/migrations/*.sql 중 아직 넣지 않은 것과 seed.sql(로컬 전용)을 넣는다.
# 기록은 Supabase CLI와 같은 supabase_migrations 스키마에 남긴다. 몇 번을 실행해도 결과가 같다.
set -eu
export PGPASSWORD="${POSTGRES_PASSWORD:-postgres}"
PSQL="psql -v ON_ERROR_STOP=1 -q -h ${PGHOST:-db} -U postgres -d postgres"

$PSQL -c "create schema if not exists supabase_migrations;
  create table if not exists supabase_migrations.schema_migrations (version text primary key, statements text[], name text);
  create table if not exists supabase_migrations.seed_files (path text primary key, hash text not null);"

for f in /supabase/migrations/*.sql; do
  name=$(basename "$f" .sql)
  version=${name%%_*}
  done_before=$($PSQL -tAc "select 1 from supabase_migrations.schema_migrations where version = '$version'")
  if [ -z "$done_before" ]; then
    echo "migrate: $name"
    $PSQL -1 -f "$f"
    $PSQL -c "insert into supabase_migrations.schema_migrations (version, name) values ('$version', '${name#*_}')"
  fi
done

seed_hash=$(md5sum /supabase/seed.sql | cut -d' ' -f1)
seeded=$($PSQL -tAc "select 1 from supabase_migrations.seed_files where path = 'seed.sql' and hash = '$seed_hash'")
if [ -z "$seeded" ]; then
  echo "migrate: seed.sql"
  $PSQL -1 -f /supabase/seed.sql
  $PSQL -c "insert into supabase_migrations.seed_files (path, hash) values ('seed.sql', '$seed_hash')
    on conflict (path) do update set hash = excluded.hash"
fi
echo "migrate: done"
