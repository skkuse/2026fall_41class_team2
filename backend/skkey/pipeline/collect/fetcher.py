"""공통 수집 규칙 (README 11.3): 공개 페이지만, robots.txt 준수(하루 캐시), 호스트마다 초당 1회 이하,
프로젝트를 밝히는 User-Agent, 요청마다 15초 제한, 실패하면 지수 백오프로 2번까지."""

from __future__ import annotations

import asyncio
import logging
import time
import urllib.robotparser
from urllib.parse import urlparse

import httpx

log = logging.getLogger("skkey.fetcher")
ROBOTS_TTL = 86400


class Fetcher:
    def __init__(
        self,
        user_agent: str,
        rate_per_host: float = 1.0,
        timeout: float = 15.0,
        retries: int = 2,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.ua = user_agent
        self.min_interval = 1.0 / rate_per_host if rate_per_host > 0 else 0.0
        self.retries = retries
        self.client = client or httpx.AsyncClient(
            timeout=timeout, follow_redirects=True, headers={"User-Agent": user_agent}
        )
        self.robots: dict[str, tuple[float, urllib.robotparser.RobotFileParser | None]] = {}
        self.last: dict[str, float] = {}
        self.locks: dict[str, asyncio.Lock] = {}
        self.blocked = 0
        self.requests = 0
        self.failures = 0

    async def close(self) -> None:
        await self.client.aclose()

    async def _wait(self, host: str) -> None:
        lock = self.locks.setdefault(host, asyncio.Lock())
        async with lock:
            gap = time.monotonic() - self.last.get(host, 0.0)
            if gap < self.min_interval:
                await asyncio.sleep(self.min_interval - gap)
            self.last[host] = time.monotonic()

    async def allowed(self, url: str) -> bool:
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        cached = self.robots.get(base)
        if cached is None or time.monotonic() - cached[0] > ROBOTS_TTL:
            rp: urllib.robotparser.RobotFileParser | None = urllib.robotparser.RobotFileParser()
            try:
                await self._wait(p.netloc)
                self.requests += 1
                r = await self.client.get(f"{base}/robots.txt")
                if r.status_code >= 400:
                    rp = None  # robots.txt가 없으면 모두 허용
                else:
                    assert rp is not None
                    rp.parse(r.text.splitlines())
            except httpx.HTTPError:
                rp = None
            self.robots[base] = (time.monotonic(), rp)
            cached = self.robots[base]
        rp = cached[1]
        return True if rp is None else rp.can_fetch(self.ua, url)

    async def get(self, url: str, max_bytes: int | None = None) -> httpx.Response | None:
        if not await self.allowed(url):
            self.blocked += 1
            log.info("robots.txt blocked a url")
            return None
        host = urlparse(url).netloc
        for attempt in range(self.retries + 1):
            await self._wait(host)
            self.requests += 1
            try:
                if max_bytes is not None:
                    async with self.client.stream("GET", url) as r:
                        size = int(r.headers.get("content-length") or 0)
                        if size > max_bytes:
                            return None
                        buf = bytearray()
                        async for chunk in r.aiter_bytes():
                            buf += chunk
                            if len(buf) > max_bytes:
                                return None
                        resp = httpx.Response(
                            r.status_code, headers=r.headers, content=bytes(buf), request=r.request
                        )
                else:
                    resp = await self.client.get(url)
                if resp.status_code >= 500:
                    raise httpx.HTTPStatusError("server error", request=resp.request, response=resp)
                if resp.status_code >= 400:
                    self.failures += 1
                    return None
                return resp
            except httpx.HTTPError:
                if attempt == self.retries:
                    self.failures += 1
                    return None
                await asyncio.sleep(2**attempt)
        return None
