"""LLM_MODE=fake: 키 없이 개발·시험하는 결정적 LLM과 임베더 (README 10.1)."""

from __future__ import annotations

import hashlib
import re
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from skkey.llm.base import LLMUnavailable, Prompt, Purpose, T, l2_normalize
from skkey.llm.schemas import (
    ClaimOut,
    CleanupEvent,
    CleanupItem,
    CleanupOut,
    CleanupPosting,
    OnlyRule,
    RerankOut,
    SettingsOut,
)

KST = timezone(timedelta(hours=9))
DIM = 768

# ------------------------------------------------------------------ 임베딩
_WORD = re.compile(r"[0-9A-Za-z가-힣]+")


class FakeEmbedder:
    """글자 2·3-gram 해시로 만든 768차원 정규화 벡터. 같은 글은 같은 벡터, 비슷한 글은 가까운 벡터."""

    dim = DIM

    def vector(self, text: str) -> list[float]:
        v = [0.0] * DIM
        for w in _WORD.findall(text.lower()):
            grams = [w] if len(w) <= 1 else []
            padded = f"^{w}$"
            for n in (2, 3):
                grams += [padded[i : i + n] for i in range(len(padded) - n + 1)]
            for g in grams:
                h = hashlib.blake2b(g.encode("utf-8"), digest_size=8).digest()
                idx = int.from_bytes(h[:4], "little") % DIM
                sign = 1.0 if h[4] & 1 else -1.0
                v[idx] += sign
        return l2_normalize(v)

    async def embed(
        self, texts: list[str], task: Literal["document", "query"] = "document"
    ) -> list[list[float]]:
        return [self.vector(t) for t in texts]


# ------------------------------------------------------------------ 날짜 파서
_DATE_PATTERNS = [
    # 2026. 11. 14.(금) 18:00 / 2026-11-14 / 2026.11.14
    re.compile(
        r"(?P<y>20\d{2})\s*[.\-/년]\s*(?P<m>\d{1,2})\s*[.\-/월]\s*(?P<d>\d{1,2})\s*[.일]?\s*(?:\([^)]{1,3}\))?"
    ),
    # 11월 14일(금)
    re.compile(r"(?P<m>\d{1,2})\s*월\s*(?P<d>\d{1,2})\s*일\s*(?:\([^)]{1,3}\))?"),
    # 11.14(금) / 11/14(금) — 괄호 요일이 있을 때만(소수·분수 오인 방지)
    re.compile(r"(?<![\d.])(?P<m>\d{1,2})\s*[./]\s*(?P<d>\d{1,2})\s*\.?\s*\([월화수목금토일]\)"),
    # (~11.19) / ~ 11/19 — 물결 뒤 짧은 날짜(기간의 끝)
    re.compile(r"~\s*(?P<m>\d{1,2})\s*[./]\s*(?P<d>\d{1,2})(?![\d.])"),
]
_TIME = re.compile(
    r"^\s*(?:[월화수목금토일](?:요일)?)?\s*,?\s*(?:\(?\s*(?P<ampm>오전|오후|AM|PM|am|pm)\s*)?(?P<h>\d{1,2})\s*(?::|시)\s*(?P<mi>\d{2})?"
)

DEADLINE_WORDS = (
    "마감",
    "기한",
    "까지",
    "신청기간",
    "신청 기간",
    "접수기간",
    "접수 기간",
    "모집기간",
    "모집 기간",
    "제출",
    "신청",
    "접수",
    "~",
)


def _mk(y: int, m: int, d: int, h: int, mi: int) -> datetime | None:
    try:
        return datetime(y, m, d, h, mi, tzinfo=KST)
    except ValueError:
        return None


def find_dates(text: str, ref: datetime) -> list[tuple[int, datetime, bool]]:
    """(위치, 시각, 시각이 적혀 있었는지) 목록. 연도가 없으면 ref 기준 가장 가까운 미래(이전 30일까지 허용)."""
    out: list[tuple[int, datetime, bool]] = []
    taken: list[tuple[int, int]] = []
    ref_k = ref.astimezone(KST)
    for p in _DATE_PATTERNS:
        for m in p.finditer(text):
            if any(a <= m.start() < b for a, b in taken):
                continue
            mo, d = int(m.group("m")), int(m.group("d"))
            if not (1 <= mo <= 12 and 1 <= d <= 31):
                continue
            y = int(m.group("y")) if "y" in m.groupdict() and m.group("y") else None
            h, mi, has_time = 23, 59, False
            t = _TIME.match(text[m.end() : m.end() + 14])
            if t:
                hh = int(t.group("h"))
                ap = (t.group("ampm") or "").lower()
                if ap in ("오후", "pm") and hh < 12:
                    hh += 12
                if 0 <= hh <= 23:
                    h, mi, has_time = hh, int(t.group("mi") or 0), True
            if y is None:
                cand = _mk(ref_k.year, mo, d, h, mi)
                if cand and cand < ref_k - timedelta(days=30):
                    cand = _mk(ref_k.year + 1, mo, d, h, mi)
            else:
                cand = _mk(y, mo, d, h, mi)
            if cand:
                out.append((m.start(), cand, has_time))
                taken.append((m.start(), m.end()))
    out.sort(key=lambda x: x[0])
    return out


STRONG_WORDS = (
    "마감",
    "기한",
    "접수기간",
    "접수 기간",
    "신청기간",
    "신청 기간",
    "모집기간",
    "모집 기간",
    "지원기간",
    "지원 기간",
    "제출기한",
    "제출 기한",
    "서류 접수",
    "원서접수",
    "원서 접수",
    "참가신청",
    "참가 신청",
    "사전신청",
    "사전 신청",
    "모집일정",
    "신청 :",
    "신청:",
    "접수 :",
    "접수:",
)
WEAK_WORDS = ("신청", "접수", "제출", "까지", "모집")
EXCLUDE_WORDS = (
    "발표",
    "면접",
    "결과",
    "교육기간",
    "교육 기간",
    "교육일시",
    "근무",
    "운영기간",
    "운영 기간",
    "행사일",
    "일시",
    "실습기간",
    "활동기간",
    "계약",
    "봉사 기간",
    "연수기간",
    "개강",
    "종강",
    "시험",
    "본선",
    "예선",
    "최종 수정일",
    "진행",
    "기간 :",
    "인턴십 전체",
)


def _line_class(line: str, is_title: bool) -> int:
    strong = any(w in line for w in STRONG_WORDS)
    if strong:
        return 3
    if is_title and "~" in line:
        return 2
    if any(w in line for w in EXCLUDE_WORDS):
        return 0
    if any(w in line for w in WEAK_WORDS):
        return 1
    return 0


def extract_deadline(text: str, posted_at: datetime) -> datetime | None:
    """신청·제출 기한: 강한 낱말(마감·기한·접수기간 등) 줄 > 제목의 (~날짜) > 약한 낱말 줄. 기간이면 끝 날짜.
    '■ 접수기간' 처럼 제목 줄과 날짜 줄이 나뉘면 다음 두 줄에서 날짜를 찾는다."""
    lines = [ln.strip() for ln in re.split(r"[\n\r]+", text) if ln.strip()]
    best: tuple[int, int, datetime] | None = None
    for idx, line in enumerate(lines):
        cls = _line_class(line, idx == 0)
        if cls == 0:
            continue
        ds = find_dates(line, posted_at)
        if not ds and cls == 3 and len(line) <= 30:  # 머리 줄 → 다음 줄의 날짜
            for nxt in lines[idx + 1 : idx + 3]:
                if any(w in nxt for w in EXCLUDE_WORDS) and not any(w in nxt for w in STRONG_WORDS):
                    break
                ds = find_dates(nxt, posted_at)
                if ds:
                    break
        if not ds:
            continue
        cand = ds[-1][1]
        if best is None or cls > best[0]:
            best = (cls, idx, cand)
    if best is None:
        return None
    d = best[2]
    if d < posted_at - timedelta(days=1):
        return None
    return d


def extract_event_time(text: str, posted_at: datetime) -> tuple[datetime | None, datetime | None]:
    for line in re.split(r"[\n\r]+", text):
        if re.search(r"(일\s*시|일\s*정|행사\s*일|날\s*짜|기\s*간|때)\s*[:：]", line):
            ds = find_dates(line, posted_at)
            if ds:
                start = ds[0][1]
                if not ds[0][2]:
                    start = start.replace(hour=0, minute=0)
                end = ds[-1][1] if len(ds) > 1 else None
                return start, end
    return None, None


def extract_field(text: str, labels: tuple[str, ...], limit: int = 120) -> str | None:
    for line in re.split(r"[\n\r]+", text):
        for lab in labels:
            m = re.search(rf"{lab}\s*[:：]\s*(.+)", line)
            if m:
                v = m.group(1).strip()
                return v[:limit] if v else None
    return None


# ------------------------------------------------------------------ 분류 낱말
TOPIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "AI·머신러닝": ("AI", "인공지능", "머신러닝", "딥러닝", "기계학습", "LLM", "생성형", "신경망"),
    "데이터·클라우드": ("데이터", "클라우드", "빅데이터", "AWS", "분산"),
    "웹·앱 개발": ("웹", "앱", "프론트엔드", "백엔드", "개발 동아리", "서비스 개발", "풀스택"),
    "보안": ("보안", "해킹", "CTF", "정보보호", "취약점", "암호"),
    "게임·그래픽스": ("게임", "그래픽스", "VR", "가상현실", "메타버스", "유니티"),
    "임베디드·IoT·로보틱스": ("임베디드", "IoT", "로봇", "로보틱스", "드론", "자율주행", "반도체"),
    "알고리즘·대회": ("알고리즘", "ICPC", "코딩테스트", "코딩 테스트", "프로그래밍 대회", "경시"),
    "창업": ("창업", "스타트업", "사업화", "창업경진"),
    "연구·대학원": ("연구", "대학원", "학부연구생", "연구실", "논문", "학석"),
    "취업·커리어": ("취업", "커리어", "채용", "진로", "멘토링", "현장실습", "인턴", "직무"),
    "공모전·해커톤": ("공모전", "해커톤", "경진대회", "아이디어톤", "대회"),
    "봉사·교류": ("봉사", "교류", "서포터즈", "학생회", "축제", "네트워킹"),
}
EVENT_WORDS = (
    "특강",
    "세미나",
    "강연",
    "설명회",
    "워크숍",
    "워크샵",
    "콘서트",
    "축제",
    "행사",
    "대회",
    "공모전",
    "해커톤",
    "경진대회",
    "캠프",
    "박람회",
    "포럼",
    "심포지엄",
    "컨퍼런스",
    "콜로키움",
    "아이디어톤",
    "부트캠프",
)
LECTURE_WORDS = (
    "특강",
    "세미나",
    "강연",
    "설명회",
    "워크숍",
    "워크샵",
    "콜로키움",
    "강좌",
    "포럼",
    "심포지엄",
    "컨퍼런스",
)
GRAD_CHANGE_WORDS = (
    "졸업요건",
    "졸업 요건",
    "교육과정",
    "이수기준",
    "이수 기준",
    "전공학점",
    "졸업평가",
    "졸업 평가",
)


def _kw_re(k: str) -> re.Pattern[str]:
    # 영문 낱말은 앞뒤가 영문이 아닐 때만(예: "AI"가 "email"에 걸리지 않게)
    if re.fullmatch(r"[A-Za-z]+", k):
        return re.compile(rf"(?<![A-Za-z]){re.escape(k)}(?![A-Za-z])", re.I)
    return re.compile(re.escape(k), re.I)


_TOPIC_RE = {t: [_kw_re(k) for k in kws] for t, kws in TOPIC_KEYWORDS.items()}


def topics_for(text: str) -> list[str]:
    return [t for t, pats in _TOPIC_RE.items() if any(p.search(text) for p in pats)]


def classify(hint: str | None, title: str, body: str) -> str:
    t = title + " " + body[:300]
    if "장학" in title:
        return "scholarship"
    if "동아리" in t and any(w in t for w in ("모집", "신입", "부원")):
        return "club"
    if "신입생" in title or "새내기" in title:
        return "freshman"
    if hint in ("school", "department", "scholarship", "club", "freshman"):
        return hint
    if "장학" in t:
        return "scholarship"
    return "school"


CAMPUS_WORDS = (
    "학과",
    "센터",
    "사업단",
    "연구실",
    "연구소",
    "대학",
    "학점연계",
    "현장실습",
    "학생",
    "소프트웨어",
    "SW",
    "교내",
    "성균관",
    "SKKU",
    "Lab",
    "LAB",
    "랩",
)


def is_corporate(title: str) -> bool:
    """[회사명]으로 시작하는 채용·인턴 글은 기업 공고(공고 대상 아님, README 1.4)."""
    m = re.match(r"\s*[\[(]\s*([^\])]{1,30})\s*[\])]", title)
    if not m:
        return any(w in title for w in ("(주)", "주식회사", "신입사원", "경력사원"))
    head = m.group(1)
    return not any(w in head for w in CAMPUS_WORDS)


def posting_category(title: str, body: str) -> str | None:
    t = title + " " + body[:500]
    if is_corporate(title) or any(w in title for w in ("채용설명회", "신입사원", "경력사원", "공채")):
        return None
    if "학부연구생" in t or "학부 연구생" in t or "학부인턴" in t.replace(" ", ""):
        return "undergrad_researcher"
    if "연구조교" in t or "연구 조교" in t or "연구원 모집" in t or "RA 모집" in t:
        return "research_assistant"
    if re.search(r"(?<![A-Za-z])TA(?![A-Za-z])", t) or "조교 모집" in t or "튜터" in t:
        return "ta"
    if ("단기" in t and "연구" in t) or "연구 프로젝트" in t or "연구프로젝트" in t:
        return "short_project"
    if "인턴" in title:
        return "intern"
    if "연구실" in title and "모집" in title:
        return "undergrad_researcher"
    return None


def summarize(title: str, body: str) -> str:
    b = re.sub(r"\s+", " ", body).strip()
    if b.startswith(title):
        b = b[len(title) :].strip()
    b = b or title
    return b[:60]


def _iso(d: datetime | None) -> str | None:
    return d.isoformat() if d else None


def fake_cleanup(notices: list[dict[str, Any]], interests: list[str]) -> CleanupOut:
    items: list[CleanupItem] = []
    for n in notices:
        title = str(n.get("title") or "")
        body = str(n.get("body") or "")
        posted = n.get("posted_at")
        posted_at = (
            datetime.fromisoformat(posted) if isinstance(posted, str) else (posted or datetime.now(KST))
        )
        if posted_at.tzinfo is None:
            posted_at = posted_at.replace(tzinfo=KST)
        text = title + "\n" + body
        deadline = extract_deadline(text, posted_at)
        category = classify(n.get("hint"), title, body)
        events: list[CleanupEvent] = []
        is_club = category == "club"
        if is_club or any(w in title for w in EVENT_WORDS):
            kind: Literal["event", "lecture", "club"] = (
                "club" if is_club else ("lecture" if any(w in title for w in LECTURE_WORDS) else "event")
            )
            start, end = extract_event_time(body, posted_at)
            if start and deadline and start < deadline and end is None:
                pass
            place = extract_field(body, ("장\\s*소", "위\\s*치", "Location"), 60)
            events.append(
                CleanupEvent(
                    kind=kind,
                    title=title[:120],
                    starts_at=_iso(start),
                    ends_at=_iso(end),
                    apply_deadline=_iso(deadline),
                    place=place,
                    topics=topics_for(text),
                )
            )
        posting = None
        pc = posting_category(title, body)
        if pc:
            hc = re.search(r"(\d{1,3})\s*명", body)
            posting = CleanupPosting(
                category=pc,  # type: ignore[arg-type]
                title=title[:200],
                field=extract_field(
                    body, ("연구\\s*분야", "연구\\s*주제", "분\\s*야", "업무\\s*내용", "주요\\s*업무"), 100
                ),
                headcount=f"{hc.group(1)}명" if hc else None,
                apply_method=extract_field(
                    body,
                    ("지원\\s*방법", "신청\\s*방법", "접수\\s*방법", "제출\\s*방법", "지원\\s*방식"),
                    200,
                ),
                deadline=_iso(deadline),
            )
        items.append(
            CleanupItem(
                id=int(n["id"]),
                category=category,  # type: ignore[arg-type]
                summary=summarize(title, body),
                deadline=_iso(deadline),
                events=events,
                posting=posting,
                grad_change=any(w in text for w in GRAD_CHANGE_WORDS),
            )
        )
    return CleanupOut(items=items)


# ------------------------------------------------------------------ 설정 글
_KIND_WORDS = {
    "동아리": "club",
    "특강": "lecture",
    "세미나": "lecture",
    "강연": "lecture",
    "행사": "event",
    "대회": "event",
}
_NEG = ("빼", "말고", "싫", "제외", "안 보", "안보", "필요 없", "필요없", "관심 없", "관심없")
_PARTICLES = re.compile(r"(은|는|이|가|을|를|에|의|도|만|과|와|으로|로|에서|하고|이랑|랑)$")


FILLER_WORDS = (
    "보여",
    "보여줘",
    "추천",
    "해줘",
    "주세요",
    "좋아",
    "위주",
    "중심",
    "많이",
    "정도",
    "같은",
    "관련",
)


def fake_settings(text: str) -> SettingsOut:
    include: list[str] = []
    exclude: list[str] = []
    exclude_kinds: list[Literal["event", "lecture", "club"]] = []
    only: list[OnlyRule] = []
    facts: list[str] = []
    for part in re.split(r"[,，.。\n;/]+|그리고", text):
        p = part.strip()
        if not p:
            continue
        m = re.search(
            r"(동아리|특강|세미나|강연|행사|대회)\s*(?:은|는)?\s*(.+?)\s*(?:동아리|특강|행사)?\s*만", p
        )
        if m:
            kind = _KIND_WORDS[m.group(1)]
            topic = _PARTICLES.sub("", m.group(2).strip())
            only.append(OnlyRule(kind=kind, topics=[topic]))  # type: ignore[arg-type]
            continue
        if any(n in p for n in _NEG):
            words = [_PARTICLES.sub("", w) for w in _WORD.findall(p)]
            words = [w for w in words if w and not any(n.strip() in w for n in _NEG) and len(w) >= 2]
            kinds = [_KIND_WORDS[w] for w in words if w in _KIND_WORDS]
            if kinds and len(words) == len(kinds):
                exclude_kinds += [k for k in kinds if k not in exclude_kinds]  # type: ignore[misc]
            else:
                exclude += [w for w in words if w not in _KIND_WORDS][:3]
            continue
        if re.search(r"(가\s*보고\s*싶|하고\s*싶|관심\s*(이|있)|계획|준비\s*중|목표)", p):
            facts.append(p[:100])
            continue
        words = [_PARTICLES.sub("", w) for w in _WORD.findall(p)]
        include += [w for w in words if len(w) >= 2 and w not in FILLER_WORDS][:5]
    return SettingsOut(
        include_topics=include, exclude_topics=exclude, exclude_kinds=exclude_kinds, only=only, facts=facts
    )


# ------------------------------------------------------------------ FakeLLM
class FakeLLM:
    """스키마에 맞는 결정적 답을 만든다. chat은 code_text로, chat_understand는 규칙 기반 파서로 넘긴다."""

    mode = "fake"

    def __init__(self) -> None:
        self.embedder = FakeEmbedder()
        self.calls: list[str] = []

    async def generate_json(
        self, purpose: Purpose, prompt: Prompt, schema: type[T], budget: Any = None
    ) -> T | None:
        self.calls.append(purpose)
        v = prompt.vars
        if purpose == "cleanup":
            return schema.model_validate(
                fake_cleanup(v.get("notices", []), v.get("interests", [])).model_dump()
            )
        if purpose == "settings":
            return schema.model_validate(fake_settings(str(v.get("text", ""))).model_dump())
        if purpose == "rerank":
            ids = [int(c["id"]) for c in v.get("candidates", [])][:6]
            return schema.model_validate(RerankOut(event_ids=ids).model_dump())
        if purpose == "claim_check":
            return schema.model_validate(ClaimOut(supports=False, quote="").model_dump())
        return None  # chat_understand → 규칙 기반 파서

    async def stream_text(self, purpose: Purpose, prompt: Prompt, budget: Any = None) -> AsyncIterator[str]:
        self.calls.append(purpose)
        raise LLMUnavailable("fake mode: chat → code_text")
        yield ""  # pragma: no cover

    async def embed(
        self, texts: list[str], task: Literal["document", "query"] = "document"
    ) -> list[list[float]]:
        return await self.embedder.embed(texts, task)
