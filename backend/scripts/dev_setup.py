"""docker compose의 setup 서비스. 로컬 DB를 처음 한 번만 채운다 (setup_local_data.sh와 같은 순서).

졸업 규칙 적재 → 실제 학교·학과 홈페이지 수집(robots.txt 준수, 3~4분) → 정리 → 시연 계정 → 학사 마감·추천 카드·지표.
- 이미 채웠으면 아무것도 하지 않는다. 다시 채우려면: docker compose run --rm setup python scripts/dev_setup.py --force
- 인터넷이 없거나 수집을 건너뛰려면 SETUP_CRAWL=0. 수집이 실패해도 나머지 단계는 계속한다.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys

import asyncpg

SUPER_DSN = os.environ.get("DATABASE_URL_SUPER", "postgresql://postgres:postgres@db:5432/postgres")
SEMESTER = os.environ.get("SEMESTER", "2027-1")
CRAWL = os.environ.get("SETUP_CRAWL", "1") != "0"
MARK = "dev-setup"


async def _marker(action: str) -> bool:
    conn = await asyncpg.connect(SUPER_DSN)
    try:
        await conn.execute(
            "create table if not exists supabase_migrations.dev_setup (step text primary key, done_at timestamptz not null default now())"
        )
        if action == "check":
            return bool(
                await conn.fetchval("select 1 from supabase_migrations.dev_setup where step = $1", MARK)
            )
        await conn.execute(
            "insert into supabase_migrations.dev_setup (step) values ($1) on conflict (step) do update set done_at = now()",
            MARK,
        )
        return True
    finally:
        await conn.close()


def step(*args: str, optional: bool = False) -> None:
    cmd = list(args) if args[0] == "python" else ["python", "-m", "skkey.pipeline", *args]
    print(f"setup: {' '.join(cmd)}", flush=True)
    result = subprocess.run(cmd, check=False)
    if result.returncode != 0:
        if optional:
            print(f"setup: 실패했지만 계속합니다 ({' '.join(args)})", flush=True)
            return
        sys.exit(result.returncode)


def main() -> None:
    if "--force" not in sys.argv and asyncio.run(_marker("check")):
        print("setup: 이미 채워져 있습니다 (다시 채우려면 --force)", flush=True)
        return
    step("load-rules")
    step("embed-interests")
    step("links-check", optional=True)
    if CRAWL:
        step("crawl", "--group=semester", "--semester", SEMESTER, optional=True)
        step("crawl", "--group=frequent", optional=True)
    step("process")
    step("postings-close")
    step("retention")
    step("python", "scripts/seed_demo.py")
    step("academic-tasks")
    step("cards")
    step("metrics")
    asyncio.run(_marker("done"))
    print(
        "setup: 완료. http://localhost:5173 에서 demo@g.skku.edu 로 로그인 (코드는 http://localhost:54324)",
        flush=True,
    )


if __name__ == "__main__":
    main()
