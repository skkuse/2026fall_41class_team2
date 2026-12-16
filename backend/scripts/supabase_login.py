"""로컬 Supabase에서 실제 이메일 OTP 흐름으로 세션을 만든다(시연·부하 시험용).

1) /auth/v1/otp 로 코드 요청(학교 도메인만) → 2) Mailpit에서 6자리 코드 읽기 → 3) /auth/v1/verify 로 세션.
사용: supabase_login.py <email>  → access_token 출력
"""

from __future__ import annotations

import os
import re
import sys
import time

import httpx

SUPA = os.environ.get("SUPABASE_URL", "http://127.0.0.1:54321")
ANON = os.environ.get(
    "SUPABASE_ANON_KEY",
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZS1kZW1vIiwicm9sZSI6ImFub24iLCJleHAiOjE5ODM4MTI5OTZ9."
    "CRXP1A7WOeoJeXxjNni43kdQwgnWNReilDMblYTn_I0",
)
MAILPIT = os.environ.get("MAILPIT_URL", "http://127.0.0.1:54324")


def latest_code(c: httpx.Client, email: str, after: float) -> str | None:
    msgs = c.get(f"{MAILPIT}/api/v1/search", params={"query": f"to:{email}"}).json().get("messages", [])
    for m in msgs:
        full = c.get(f"{MAILPIT}/api/v1/message/{m['ID']}").json()
        body = (full.get("Text") or "") + (full.get("HTML") or "")
        found = re.search(r"인증 코드:\s*(?:<strong>)?(\d{6})", body)
        if found:
            return found.group(1)
    return None


def login(email: str) -> dict:
    h = {"apikey": ANON, "Content-Type": "application/json"}
    with httpx.Client(timeout=15) as c:
        try:
            c.delete(f"{MAILPIT}/api/v1/search", params={"query": f"to:{email}"})
        except httpx.HTTPError:
            pass
        t0 = time.time()
        r = c.post(f"{SUPA}/auth/v1/otp", headers=h, json={"email": email, "create_user": True})
        r.raise_for_status()
        code = None
        for _ in range(40):
            code = latest_code(c, email, t0)
            if code:
                break
            time.sleep(0.25)
        if not code:
            raise SystemExit("인증 코드 메일을 찾지 못했습니다")
        r = c.post(f"{SUPA}/auth/v1/verify", headers=h, json={"type": "email", "email": email, "token": code})
        r.raise_for_status()
        return r.json()


if __name__ == "__main__":
    print(login(sys.argv[1])["access_token"])
