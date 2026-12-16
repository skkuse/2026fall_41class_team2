-- 로컬·시험용 데이터. 운영에는 적용하지 않는다.
-- 로컬 DB 로그인 비밀번호 (운영 비밀번호는 Render 환경 설정과 GitHub Secrets에만 둔다)
alter role api_rw      password 'api_rw_local';
alter role agent_ro    password 'agent_ro_local';
alter role pipeline_rw password 'pipeline_rw_local';
alter role backup_ro   password 'backup_ro_local';
