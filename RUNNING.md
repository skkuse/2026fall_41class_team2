# SKKEY 실행·운영 안내

시스템 소개는 [README.md](README.md)에 있다.

## 1. 로컬 실행 (외부 계정 없이)

필요한 것: Docker (Docker Desktop 또는 Docker Engine + compose 플러그인). GitHub Codespaces에서는 아무것도 설치하지 않아도 된다.

```bash
docker compose up
```

- 웹: http://localhost:5173 · API: http://localhost:8000/api/v1 (문서 `/api/v1/docs`) · 상태 확인: http://localhost:8000/health
- 인증 코드 메일: http://localhost:54324 (Mailpit — 로컬 로그인 서버는 실제 메일을 보내지 않는다)
- 기본값: `LLM_MODE=fake`, `AGENT_MODE=inprocess`. 운영자 이메일은 `ADMIN_EMAILS`(compose 기본값 `demo@g.skku.edu,admin-e2e@g.skku.edu`).
- 구성(`docker-compose.yml`): `db`(Supabase PostgreSQL) · `auth`(Supabase Auth) · `gateway`(`/auth/v1` 주소, 포트 54321) · `mail`(Mailpit) · `migrate`(마이그레이션과 `seed.sql`) · `backend`(소스 저장 시 재시작) · `setup`(처음 한 번 데이터 채우기) · `web`(소스 저장 시 반영, `/api`·`/auth/v1`을 넘겨 줌).

### 처음 한 번: 졸업 규칙·학교 지식 싣기 + 시연 계정

`docker compose up`이 `setup` 서비스(`backend/scripts/dev_setup.py`)로 자동으로 한 번 돌린다: 졸업 규칙 적재 → 실제 학교·학과 홈페이지 수집(robots.txt 준수, 호스트당 초당 1회라 3~4분) → 정리 → 시연 계정 생성 → 학사 마감·추천 카드·지표. 정기 작업과 같은 CLI(`python -m skkey.pipeline <작업>`)를 쓴다.

- 이미 채웠으면 건너뛴다. 다시 채우기: `docker compose run --rm setup python scripts/dev_setup.py --force`
- 처음부터 다시: `docker compose down -v` 후 `docker compose up`
- 인터넷 없이(수집 건너뛰기): `SETUP_CRAWL=0 docker compose up`

### 시연용 계정

| 항목 | 값 |
|---|---|
| 이메일 | `demo@g.skku.edu` (운영자 권한 포함 — 학생 화면과 관리자 화면 모두 시연 가능) |
| 로그인 | 로그인 화면에 이메일 입력 → Mailpit(http://localhost:54324)에서 "SKKEY 인증 코드" 메일의 6자리 입력 |
| 채워 둔 데이터 | 2024학번, 관심 분야 3개, 이수 내역 17건(과목 11·영역 6), 직접 추가 할 일 4건, 학사 마감 할 일, 설정 글("AI 특강 위주로…"), 졸업요건 대화 1건, 추천 카드 6장, 꼭 알아야 할 것 2건 |

스크립트로 세션 토큰을 얻을 수도 있다(같은 OTP 흐름): `cd backend && uv run python scripts/supabase_login.py demo@g.skku.edu`

> 주의: 백엔드 시험과 `scripts/schemathesis.sh`는 같은 로컬 DB를 쓰고, Schemathesis는 운영자 토큰으로 데이터를 무작위로 고친다. 시연 직전에는 돌리지 않거나, 돌린 뒤 `docker compose down -v` 후 `docker compose up`으로 다시 만든다.

## 2. 시험

CI와 같은 백엔드 검사(ruff·mypy·import-linter·pytest)를 compose로 한 번에:

```bash
docker compose run --rm test
```

uv가 있으면 호스트에서도 같은 DB(54322)로 돌릴 수 있다:

```bash
cd backend && uv run pytest -q
```

```bash
cd backend && uv run python -m skkey.metrics.evaluate --fail-under-target
```

```bash
cd backend && ./scripts/schemathesis.sh
```

```bash
cd web && pnpm lint && pnpm exec tsc -b && pnpm test && pnpm build
```

```bash
cd web && pnpm exec playwright install chromium && pnpm e2e
```

부하 시험(100명, 홈 P95 3초 이하): `docker compose run --rm loadtest` (끝에 SRS 기준 통과 여부가 나온다). 백업 복원 연습: `backend/scripts/restore_drill.sh`.

## 3. 배포할 때 사용자가 할 일

운영 환경(Supabase·Render·Vercel)을 새로 만들 때는 아래 순서대로 한다.

1. **GitHub**: `ci` 워크플로는 push·PR마다 돈다. 배포·정기 작업 워크플로는 저장소 변수 `HOSTING_ENABLED=true`와 아래 6번의 Secrets를 등록해야 돈다.
2. **Supabase Free 프로젝트(뭄바이, ap-south-1)**
   - `supabase link` 후 `supabase db push` (마이그레이션 1개). `Exposed schemas`는 `public`만.
   - Auth → Email: OTP 길이 6, 만료 600초, 메일 템플릿에 `supabase/templates/otp.html` 내용("SKKEY 인증 코드: {{ .Token }}").
   - Auth → SMTP: Gmail 앱 비밀번호 또는 Brevo 등으로 연결(보내는 이름 "SKKEY"), 받은편지함 도착 확인.
   - SQL 편집기에서 DB 로그인 4개 비밀번호 설정: `alter role api_rw password '…'`(agent_ro, pipeline_rw, backup_ro도). `supabase/seed.sql`은 로컬 전용이라 운영에 적용하지 않는다.
   - 연결 주소는 Supavisor 트랜잭션 모드(6543), 사용자 이름 `<role>.<project_ref>`.
3. **OpenAI 키**: 조교님 키를 받으면 `backend/skkey/llm/models.yaml`의 `small` 모델 ID와 가격, 하루 예산을 대시보드 값으로 고친다. 개발 PC에서 `LLM_MODE=record`로 시험·평가를 한 번 돌려 `tests/cassettes/`를 만들고 커밋한다(CI는 `replay`). M-02는 이때 실제 모델로 다시 잰다.
4. **Render 무료 웹 서비스(싱가포르, Docker)**: `backend/Dockerfile`(빌드 컨텍스트 = 리포지토리 루트), 자동 배포 끔, deploy hook 생성. 환경 변수: `APP_ENV=production`, `ALLOWED_ORIGINS`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL_API/AGENT`, `OPENAI_API_KEY`, `LLM_MODE=live`, `ICS_ENCRYPTION_KEY`(Fernet 키 새로 생성), `ANON_ID_SECRET`(새 비밀), `ADMIN_EMAILS`, `GIT_SHA`.
5. **Vercel Hobby**: `web/` 디렉터리, `VITE_API_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`. `web/vercel.json`의 CSP `connect-src`를 실제 Render·Supabase 주소로 좁힌다.
6. **GitHub Secrets**: `DATABASE_URL_PIPELINE/AGENT/API/BACKUP`, `SUPABASE_DB_URL`, `OPENAI_API_KEY`, `ICS_ENCRYPTION_KEY`, `ANON_ID_SECRET`, `ADMIN_EMAILS`, `AGE_PUBLIC_KEY`(age 개인 키는 운영자만 보관), `RENDER_DEPLOY_HOOK`, `API_BASE_URL`.
7. **UptimeRobot**: 5분마다 `https://<render 주소>/health`.
8. **학기 준비**: `pipeline-semester.yml`을 손으로 실행(학기 입력), 개설강좌 CSV(`backend/seed/offered_courses/`), 신입생 체크리스트(`backend/skkey/pipeline/data/freshman_checklist.yaml`), 꼭 알아야 할 것 지정.
9. **사람이 재야 하는 지표**: M-06(설문), M-12·M-13(기준선·인수 시험)은 `evaluation/survey/`, `evaluation/baseline/` 양식으로 측정해 관리자 → 지표 탭에 입력.
