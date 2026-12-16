"""부하 시험용 학생 N명을 만들고(로컬 DB) APP_ENV=test 토큰을 tokens.txt에 쓴다. 사용: uv run python ../loadtest/setup_users.py 100 http://localhost:8001/api/v1"""

import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from skkey.db.pool import create_pool  # noqa: E402
from tests.conftest import SUPER_DSN, create_auth_user, make_token  # noqa: E402


async def main(n: int, base: str) -> None:
    pool = await create_pool(SUPER_DSN, 1, 4)
    toks = []
    async with httpx.AsyncClient(timeout=60) as c:
        for i in range(n):
            email = f"load{i:03d}@g.skku.edu"
            async with pool.acquire() as conn:
                uid = await conn.fetchval("select id::text from auth.users where email = $1", email)
            if uid is None:
                uid = await create_auth_user(pool, email)
            tok = make_token(uid, email, exp=6 * 3600)
            h = {"Authorization": f"Bearer {tok}"}
            await c.post(f"{base}/me/onboarding", headers=h, json={"consent": True, "student_no": f"2024{i:06d}",
                                                                   "interests": ["AI·머신러닝", "웹·앱 개발"]})
            await c.put(f"{base}/transcript", headers=h, json={"records": [
                {"course_code": "SWE2015", "credit": 3, "area": "major_core"}, {"credit": 9, "area": "lib_science"}]})
            toks.append(tok)
    await pool.close()
    Path(__file__).with_name("tokens.txt").write_text("\n".join(toks))
    print(f"{n} users ready")


asyncio.run(main(int(sys.argv[1]), sys.argv[2]))
