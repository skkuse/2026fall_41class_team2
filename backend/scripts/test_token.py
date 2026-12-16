"""시험용 사용자를 만들고(로컬 DB 슈퍼유저) APP_ENV=test 토큰을 출력한다. 사용: test_token.py <email> [--onboard URL]"""

import asyncio
import sys

import httpx

sys.path.insert(0, ".")
from tests.conftest import SUPER_DSN, create_auth_user, make_token  # noqa: E402


async def main() -> None:
    import asyncpg

    email = sys.argv[1]
    base = sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == "--onboard" else None
    pool = await asyncpg.create_pool(SUPER_DSN, statement_cache_size=0)
    async with pool.acquire() as c:
        uid = await c.fetchval("select id::text from auth.users where email = $1", email)
    if uid is None:
        uid = await create_auth_user(pool, email)
    await pool.close()
    tok = make_token(uid, email, exp=24 * 3600)
    if base:
        async with httpx.AsyncClient(timeout=30) as c:
            await c.post(f"{base}/me/onboarding", headers={"Authorization": f"Bearer {tok}"},
                         json={"consent": True, "student_no": "2024312345", "interests": ["AI·머신러닝", "보안"]})
    print(tok)


asyncio.run(main())
