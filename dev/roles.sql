-- docker compose 로컬 DB를 처음 만들 때 한 번 실행된다 (supabase/postgres 이미지의 init-scripts).
-- Supabase Auth(GoTrue)가 쓰는 DB 로그인에 로컬 비밀번호를 준다. 운영(Supabase 클라우드)에는 쓰지 않는다.
\set pgpass `echo "$POSTGRES_PASSWORD"`
alter user supabase_auth_admin with password :'pgpass';
alter user authenticator with password :'pgpass';
