-- SKKEY 초기 스키마 (README 7절)
-- knowledge: 학교 지식 / private: 학생·운영 데이터

create schema if not exists extensions;
create extension if not exists vector with schema extensions;
create schema if not exists knowledge;
create schema if not exists private;

-- ---------------------------------------------------------------------------
-- 7.1 knowledge
-- ---------------------------------------------------------------------------
create table knowledge.raw_documents (
  raw_id        bigserial primary key,
  source        text not null,
  url           text not null unique,
  title         text,
  posted_at     timestamptz,
  html          text,
  text          text,
  content_hash  text not null,
  fetched_at    timestamptz not null default now(),
  processed_at  timestamptz,
  process_error text,
  fail_count    int not null default 0,         -- 보조: 정리 실패 횟수(3회면 needs_review)
  meta          jsonb not null default '{}'     -- 보조: 게시판 분류 표시([학사] 등)
);
create index on knowledge.raw_documents (processed_at) where processed_at is null;

create table knowledge.notices (
  notice_id    bigserial primary key,
  raw_id       bigint references knowledge.raw_documents(raw_id) on delete set null,
  category     text not null check (category in ('school','department','scholarship','club','freshman')),
  title        text not null,
  summary      text not null,
  posted_at    timestamptz not null,
  url          text not null unique,
  deadline     timestamptz,
  must_from    timestamptz,
  must_to      timestamptz,
  needs_review boolean not null default false,
  source       text                                -- 보조: sources.yaml id
);
create index on knowledge.notices (category, posted_at desc);
create index on knowledge.notices (must_from, must_to);

create table knowledge.events (
  event_id       bigserial primary key,
  notice_id      bigint references knowledge.notices(notice_id) on delete cascade,
  kind           text not null check (kind in ('event','lecture','club')),
  title          text not null,
  starts_at      timestamptz,
  ends_at        timestamptz,
  apply_deadline timestamptz,
  place          text,
  topics         text[] not null default '{}'
);
create index on knowledge.events (notice_id);

create table knowledge.offered_courses (
  offering_id  bigserial primary key,
  semester     text not null,
  course_code  text not null,
  course_name  text not null,
  credit       numeric(3,1) not null,
  area         text not null,
  prerequisite text[],
  unique (semester, course_code)
);

create table knowledge.grad_rules (
  rule_id          text primary key,
  admission_year   int  not null,
  area             text not null,
  kind             text not null check (kind in ('credit','course','evaluation','meta')),
  required_credit  numeric(4,1) not null default 0,
  required_courses text[] not null default '{}',
  article          text not null,
  source_url       text not null,
  detail           jsonb not null default '{}',
  version          text not null
);
create index on knowledge.grad_rules (admission_year);

create table knowledge.knowledge_chunks (
  chunk_id   bigserial primary key,
  doc_type   text not null check (doc_type in ('grad_rule','regulation','notice','event','interest')),
  source_url text not null,
  text       text not null,
  embedding  extensions.vector(768) not null,
  ref_id     bigint,
  created_at timestamptz not null default now()
);
create index on knowledge.knowledge_chunks using hnsw (embedding extensions.vector_cosine_ops);
create index on knowledge.knowledge_chunks (doc_type, source_url);
create index on knowledge.knowledge_chunks (doc_type, ref_id);

-- ---------------------------------------------------------------------------
-- 7.2 private
-- ---------------------------------------------------------------------------
create table private.users (
  user_id            uuid primary key references auth.users(id) on delete cascade,
  email              text not null unique,
  role               text not null default 'student' check (role in ('student','admin')),
  consent_at         timestamptz not null,
  last_seen_at       timestamptz,
  created_at         timestamptz not null default now(),
  cards_requested_at timestamptz,
  cards_generated_at timestamptz
);

create table private.memory (
  memory_id  bigserial primary key,
  user_id    uuid not null references private.users(user_id) on delete cascade,
  category   text not null check (category in ('interest','reaction','fact','academic','preference')),
  content    text not null,
  source     text not null check (source in ('signup','setting','reaction','chat','user_edit')),
  updated_at timestamptz not null default now(),
  key        text,
  value      jsonb
);
create index on private.memory (user_id, category);
create unique index memory_user_key_uq on private.memory (user_id, key) where key is not null and key not like 'fact:%';

create table private.tasks (
  task_id           bigserial primary key,
  user_id           uuid not null references private.users(user_id) on delete cascade,
  source            text not null check (source in ('ics','academic','notice','manual','posting')),
  title             text not null,
  kind              text not null check (kind in ('lecture','quiz','assignment','exam','other')),
  due_at            timestamptz not null,
  status            text not null default 'todo' check (status in ('todo','done')),
  done_at           timestamptz,
  estimated_minutes int check (estimated_minutes between 5 and 600),
  external_uid      text,
  course_name       text,
  url               text,
  unique (user_id, source, external_uid)
);
create index on private.tasks (user_id, status, due_at);

create table private.ics_links (
  ics_link_id    bigserial primary key,
  user_id        uuid not null unique references private.users(user_id) on delete cascade,
  encrypted_url  text not null,
  last_synced_at timestamptz,
  last_error     text
);

create table private.candidate_dismissals (
  user_id   uuid not null references private.users(user_id) on delete cascade,
  notice_id bigint not null,
  primary key (user_id, notice_id)
);

create table private.recommendations (
  rec_id     bigserial primary key,
  user_id    uuid not null references private.users(user_id) on delete cascade,
  event_id   bigint not null,
  shown_at   timestamptz not null default now(),
  reaction   text check (reaction in ('saved','not_interested')),
  reacted_at timestamptz,
  method     text not null default 'embedding' check (method in ('llm','embedding')),
  unique (user_id, event_id)
);

create table private.transcripts (
  record_id   bigserial primary key,
  user_id     uuid not null references private.users(user_id) on delete cascade,
  course_code text,
  course_name text,
  credit      numeric(4,1) not null check (credit > 0 and credit <= 150),
  semester    text,
  area        text not null,
  updated_at  timestamptz not null default now()
);
create unique index on private.transcripts (user_id, course_code) where course_code is not null;

create table private.roadmaps (
  roadmap_id      bigserial primary key,
  user_id         uuid not null references private.users(user_id) on delete cascade,
  semester        text not null,
  course_codes    text[] not null,
  candidate_codes jsonb,
  articles        text[] not null,
  violations      int not null default 0 check (violations = 0),
  plan_id         uuid not null,
  target_semester text not null,
  created_at      timestamptz not null default now(),
  detail          jsonb                            -- 보조: 학기 전체 객체(과목 칩 다시 그리기용)
);
create index on private.roadmaps (user_id, created_at desc);

create table private.postings (
  posting_id   bigserial primary key,
  source_url   text not null unique,
  fetched_at   timestamptz not null,
  title        text not null,
  category     text not null check (category in ('undergrad_researcher','research_assistant','intern','ta','short_project')),
  field        text,
  headcount    text,
  apply_method text,
  deadline     timestamptz,
  status       text not null default 'open' check (status in ('open','closed','removed')),
  closed_at    timestamptz                         -- 보조: closed 된 시각(90일 뒤 삭제)
);

create table private.links (
  link_id         bigserial primary key,
  name            text not null,
  url             text not null,
  last_checked_at timestamptz,
  is_alive        boolean,
  sort_order      int not null default 0
);

create table private.chat_messages (
  msg_id     bigserial primary key,
  user_id    uuid not null references private.users(user_id) on delete cascade,
  role       text not null check (role in ('user','assistant')),
  content    text not null,
  created_at timestamptz not null default now(),
  payload    jsonb
);
create index on private.chat_messages (user_id, created_at);

create table private.metric_logs (
  log_id     bigserial primary key,
  metric_id  text not null,
  value      numeric not null,
  target     numeric not null,
  period     text not null,
  created_at timestamptz not null default now(),
  subject    text,
  note       text
);
create index on private.metric_logs (metric_id, period);

create table private.reports (
  report_id   bigserial primary key,
  user_id     uuid not null references private.users(user_id) on delete cascade,
  msg_id      bigint references private.chat_messages(msg_id) on delete set null,
  kind        text not null check (kind in ('student','auto','task')),
  content     text not null,
  status      text not null default 'open' check (status in ('open','resolved')),
  resolution  text check (resolution in ('student_misunderstanding','rule_data_error','rule_changed','department_exception')),
  created_at  timestamptz not null default now(),
  resolved_at timestamptz,
  ref_url     text,
  admin_note  text
);
create index on private.reports (status, kind);

-- ---------------------------------------------------------------------------
-- 7.3 DB 로그인, 권한, RLS
-- 비밀번호는 여기 두지 않는다(로컬은 seed.sql, 운영은 운영자가 직접 alter role).
-- ---------------------------------------------------------------------------
do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'api_rw') then
    create role api_rw login noinherit;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'agent_ro') then
    create role agent_ro login noinherit;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'pipeline_rw') then
    create role pipeline_rw login noinherit;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'backup_ro') then
    create role backup_ro login noinherit;
  end if;
end $$;

alter role api_rw      set search_path = private, knowledge, extensions, public;
alter role agent_ro    set search_path = knowledge, extensions, public;
alter role pipeline_rw set search_path = knowledge, private, extensions, public;
alter role backup_ro   set search_path = private, public;

-- 브라우저 역할과 public에는 두 스키마 권한을 주지 않는다
revoke all on schema knowledge, private from public;
revoke all on all tables in schema knowledge from public;
revoke all on all tables in schema private from public;
do $$
declare r text;
begin
  foreach r in array array['anon','authenticated','service_role'] loop
    if exists (select 1 from pg_roles where rolname = r) then
      execute format('revoke all on schema knowledge, private from %I', r);
      execute format('revoke all on all tables in schema knowledge from %I', r);
      execute format('revoke all on all tables in schema private from %I', r);
      execute format('revoke all on all sequences in schema knowledge from %I', r);
      execute format('revoke all on all sequences in schema private from %I', r);
    end if;
  end loop;
end $$;

grant usage on schema extensions to api_rw, agent_ro, pipeline_rw;

-- api_rw
grant usage on schema private, knowledge to api_rw;
grant select, insert, update, delete on all tables in schema private to api_rw;
grant usage, select on all sequences in schema private to api_rw;
grant select on all tables in schema knowledge to api_rw;
grant update (must_from, must_to) on knowledge.notices to api_rw;

-- agent_ro: 학교 지식 5개 테이블 읽기만
grant usage on schema knowledge to agent_ro;
grant select on knowledge.notices, knowledge.events, knowledge.offered_courses,
                knowledge.grad_rules, knowledge.knowledge_chunks to agent_ro;

-- pipeline_rw
grant usage on schema knowledge, private to pipeline_rw;
grant select, insert, update, delete on all tables in schema knowledge to pipeline_rw;
grant usage, select on all sequences in schema knowledge to pipeline_rw;
grant select, insert, update, delete on private.tasks, private.recommendations, private.metric_logs,
      private.links, private.postings, private.reports, private.ics_links to pipeline_rw;
grant usage, select on all sequences in schema private to pipeline_rw;
grant select on private.users, private.memory, private.candidate_dismissals,
      private.transcripts, private.chat_messages to pipeline_rw;
-- [구현 결정] 정기 카드 작업이 마지막 생성 시각을 남길 수 있게 이 컬럼만 쓰기 허용
grant update (cards_generated_at) on private.users to pipeline_rw;

-- backup_ro
grant usage on schema private to backup_ro;
grant select on all tables in schema private to backup_ro;
grant usage, select on all sequences in schema private to backup_ro;

-- RLS
do $$
declare t text;
begin
  foreach t in array array['users','memory','tasks','ics_links','candidate_dismissals','recommendations',
                           'transcripts','roadmaps','postings','links','chat_messages','metric_logs','reports'] loop
    execute format('alter table private.%I enable row level security', t);
    execute format('alter table private.%I force row level security', t);
    execute format('create policy backup_read on private.%I for select to backup_ro using (true)', t);
  end loop;

  -- 학생 본인 행만 (admin_service 서비스 함수는 전체)
  foreach t in array array['users','memory','tasks','ics_links','candidate_dismissals','recommendations',
                           'transcripts','roadmaps','chat_messages','reports'] loop
    execute format($p$create policy api_student on private.%I for all to api_rw
      using (user_id = nullif(current_setting('app.user_id', true), '')::uuid
             or current_setting('app.role', true) = 'admin_service')
      with check (user_id = nullif(current_setting('app.user_id', true), '')::uuid
             or current_setting('app.role', true) = 'admin_service')$p$, t);
  end loop;

  -- 공유·운영 데이터 (쓰기는 API 서비스가 운영자만 허용)
  foreach t in array array['postings','links','metric_logs'] loop
    execute format('create policy api_shared on private.%I for all to api_rw using (true) with check (true)', t);
  end loop;

  -- 정기 작업: 읽기·쓰기 테이블
  foreach t in array array['tasks','recommendations','metric_logs','links','postings','reports','ics_links'] loop
    execute format('create policy pipeline_all on private.%I for all to pipeline_rw using (true) with check (true)', t);
  end loop;
  -- 정기 작업: 읽기 전용 테이블
  foreach t in array array['users','memory','candidate_dismissals','transcripts','chat_messages'] loop
    execute format('create policy pipeline_read on private.%I for select to pipeline_rw using (true)', t);
  end loop;
end $$;
create policy pipeline_cards_done on private.users for update to pipeline_rw using (true) with check (true);

-- ---------------------------------------------------------------------------
-- 16.3 학교 이메일만 가입 (Auth 트리거)
-- ---------------------------------------------------------------------------
create or replace function private.enforce_school_email() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if lower(split_part(new.email, '@', 2)) not in ('skku.edu', 'g.skku.edu') then
    raise exception 'SKKEY: school email only';
  end if;
  return new;
end $$;
revoke all on function private.enforce_school_email() from public;

drop trigger if exists enforce_school_email on auth.users;
create trigger enforce_school_email before insert on auth.users
  for each row execute function private.enforce_school_email();
