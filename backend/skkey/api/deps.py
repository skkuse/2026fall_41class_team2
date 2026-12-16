"""인증, 역할, 세션 만료, DB 연결, user_id 설정 (README 8.1)."""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import jwt
from fastapi import Depends, Request

from skkey.api.errors import ApiError
from skkey.db.pool import tx
from skkey.metrics.events import record_event
from skkey.rules.semester import to_kst
from skkey.settings import Settings

log = logging.getLogger("skkey.auth")

SCHOOL_DOMAINS = ("skku.edu", "g.skku.edu")
SESSION_IDLE = timedelta(days=7)


def anon_id(settings: Settings, user_id: str) -> str:
    return hmac.new(settings.anon_id_secret.encode(), user_id.encode(), hashlib.sha256).hexdigest()[:32]


def is_school_email(email: str) -> bool:
    return email.lower().rsplit("@", 1)[-1] in SCHOOL_DOMAINS if "@" in email else False


class JWKSCache:
    """JWKS는 10분 캐시, kid를 모르면 한 번 새로 받는다."""

    def __init__(self, url: str) -> None:
        self.url = url
        self.keys: dict[str, dict[str, Any]] = {}
        self.fetched = 0.0

    async def _refresh(self) -> None:
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.get(self.url)
            r.raise_for_status()
            self.keys = {k.get("kid", ""): k for k in r.json().get("keys", [])}
            self.fetched = time.monotonic()

    async def get(self, kid: str | None) -> dict[str, Any] | None:
        if time.monotonic() - self.fetched > 600 or (kid not in self.keys):
            try:
                await self._refresh()
            except Exception:  # noqa: BLE001
                log.warning("jwks fetch failed")
        if kid in self.keys:
            return self.keys[kid]
        if kid is None and len(self.keys) == 1:
            return next(iter(self.keys.values()))
        return None


@dataclass
class Identity:
    user_id: str
    email: str
    auth_time: float


@dataclass
class CurrentUser:
    user_id: str
    email: str
    role: str
    last_seen_at: datetime | None
    anon_id: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def _bearer(request: Request) -> str:
    h = request.headers.get("authorization", "")
    if not h.lower().startswith("bearer "):
        raise ApiError("unauthorized")
    return h.split(" ", 1)[1].strip()


async def verify_token(request: Request, token: str) -> dict[str, Any]:
    settings: Settings = request.app.state.settings
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as e:
        raise ApiError("unauthorized") from e
    alg = header.get("alg")
    try:
        if alg in ("ES256", "RS256"):
            jwk = await request.app.state.jwks.get(header.get("kid"))
            if not jwk:
                raise ApiError("unauthorized")
            key = jwt.PyJWK(jwk).key
            return jwt.decode(token, key, algorithms=[alg], audience="authenticated")
        if alg == "HS256":
            secret = settings.supabase_jwt_secret
            if settings.app_env == "test":
                secret = settings.test_jwt_secret
            if not secret:
                raise ApiError("unauthorized")
            return jwt.decode(token, secret, algorithms=["HS256"], audience="authenticated")
    except jwt.PyJWTError as e:
        raise ApiError("unauthorized") from e
    raise ApiError("unauthorized")


async def get_identity(request: Request) -> Identity:
    cached = getattr(request.state, "identity", None)
    if cached:
        return cached  # type: ignore[no-any-return]
    claims = await verify_token(request, _bearer(request))
    email = str(claims.get("email") or "")
    sub = str(claims.get("sub") or "")
    if not sub:
        raise ApiError("unauthorized")
    if not is_school_email(email):
        raise ApiError("forbidden", "학교 이메일(@skku.edu, @g.skku.edu)만 쓸 수 있어요.")
    # 로그인 시각: amr의 인증 시각(토큰 갱신으로 바뀌지 않음). 없으면 iat
    amr_times = [
        float(a["timestamp"]) for a in claims.get("amr") or [] if isinstance(a, dict) and a.get("timestamp")
    ]
    auth_time = max(amr_times) if amr_times else float(claims.get("iat") or 0)
    ident = Identity(user_id=sub, email=email.lower(), auth_time=auth_time)
    request.state.identity = ident
    return ident


async def load_user_row(request: Request, user_id: str) -> dict[str, Any] | None:
    async with tx(request.app.state.pool_api, user_id) as conn:
        row = await conn.fetchrow(
            "select user_id::text, email, role, last_seen_at from private.users where user_id = $1", user_id
        )
    return dict(row) if row else None


async def touch_session(request: Request, ident: Identity, row: dict[str, Any]) -> None:
    """세션 만료 판정과 하루 한 번 last_seen_at 갱신 (3.1-7)."""
    settings: Settings = request.app.state.settings
    now = datetime.now(UTC)
    last: datetime | None = row["last_seen_at"]
    returning = False
    if last is not None and now - last > SESSION_IDLE:
        # 마지막 요청 뒤에 새로 로그인한 토큰이면 복귀로 보고, 아니면 만료
        if ident.auth_time <= last.timestamp():
            raise ApiError("session_expired")
        returning = True
    if last is None or to_kst(last).date() < to_kst(now).date():
        async with tx(request.app.state.pool_api, ident.user_id) as conn:
            await conn.execute(
                "update private.users set last_seen_at = $2 where user_id = $1", ident.user_id, now
            )
            if returning:
                await conn.execute(
                    "update private.users set cards_requested_at = $2 where user_id = $1", ident.user_id, now
                )
            await record_event(
                conn,
                "login",
                1,
                period=to_kst(now).date().isoformat(),
                subject=anon_id(settings, ident.user_id),
            )
        if returning:
            request.app.state.bg.enqueue_cards(ident.user_id)


async def get_user(request: Request, ident: Identity = Depends(get_identity)) -> CurrentUser:
    row = await load_user_row(request, ident.user_id)
    if row is None:
        raise ApiError("onboarding_required")
    await touch_session(request, ident, row)
    settings: Settings = request.app.state.settings
    return CurrentUser(
        user_id=ident.user_id,
        email=row["email"],
        role=row["role"],
        last_seen_at=row["last_seen_at"],
        anon_id=anon_id(settings, ident.user_id),
    )


async def get_admin(user: CurrentUser = Depends(get_user)) -> CurrentUser:
    if not user.is_admin:
        raise ApiError("forbidden", "운영자만 들어갈 수 있어요.")
    return user
