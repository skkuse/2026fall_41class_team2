"""졸업요건 Agent: LangGraph 그래프 (README 9.5).

understand → (빠진 정보?) ask_missing | diagnose | roadmap | claim | retrieve → explain → propose_memory
숫자는 코드가(규칙 엔진·로드맵 빌더·검증기), 말은 LLM이. LLM 글에 결과에 없는 숫자가 있으면 code_text로 바꾼다.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections.abc import AsyncIterator
from typing import Any, TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

from skkey.agent.graduation import code_text as ct
from skkey.agent.graduation.claim import check_claim
from skkey.agent.graduation.parser import parse
from skkey.contracts.agent import (
    AgentEvent,
    ChatTurn,
    CitationData,
    CitationEvent,
    FinalData,
    FinalEvent,
    InfeasibleData,
    MemoryData,
    MemoryEvent,
    NeedsCheckData,
    NeedsCheckEvent,
    NeedsCheckItem,
    QuestionData,
    QuestionEvent,
    ResultData,
    ResultEvent,
    StatusData,
    StatusEvent,
    StudentContext,
    TokenData,
    TokenEvent,
)
from skkey.contracts.domain import Citation, Diagnosis, GradRule, MemoryUpdate, Transcript, TranscriptRecord
from skkey.llm.base import LLMUnavailable, Prompt
from skkey.llm.schemas import UnderstandOut
from skkey.rules import semester as sem

DEFAULT_CREDITS = 18
NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def nums(text: str) -> set[str]:
    """글 속 숫자 집합. 결과 JSON의 49.0과 LLM 글의 49가 같은 숫자로 비교되도록 끝의 .0은 뗀다."""
    return {re.sub(r"\.0+$", "", n) for n in NUM_RE.findall(text)}


class State(TypedDict, total=False):
    ctx: StudentContext
    transcript: Transcript
    history: list[ChatTurn]
    message: str
    rules: list[GradRule]
    intent: str
    slots: dict[str, Any]
    diagnosis: Diagnosis | None
    result: dict[str, Any]
    citations: list[Citation]
    needs_check: list[NeedsCheckItem]
    proposals: list[MemoryUpdate]
    snippets: list[dict[str, Any]]
    rule_hits: list[str]  # 질문에 이름이 나온 평가 항목 규정의 rule_id
    text: str
    text_source: str
    done: bool
    started: float  # 질문을 받은 시각 (time.monotonic())


# LLM 설명은 질문을 받은 뒤 이 시간 안에 끝나야 한다. 넘으면 코드가 만든 글로 답한다.
# 채팅 전체 제한(20초, SRS 3.3.2) 안에 답이 나가도록 여유를 둔다.
EXPLAIN_DEADLINE_S = 16.0

# 인사·잡담처럼 설명할 결과도 학교 자료도 없을 때의 안내 글 (LLM을 부르지 않는다)
GUIDE_TEXT = (
    "안녕하세요! 저는 SKKEY 졸업요건 도우미예요. 이수 내역을 바탕으로 남은 졸업요건, "
    "졸업까지의 학기별 로드맵, 학기별 추천 과목을 알려 드려요. "
    '"졸업까지 뭐가 남았어?"나 "2028년 2학기에 졸업하려면 뭘 들어야 해?"처럼 물어봐 주세요.'
)

# LLM 글에 이 말이 있으면 지시문·내부 자료가 새어 나온 것으로 보고 코드 글로 바꾼다
INTERNAL_RE = re.compile(
    r"json|citations?|infeasible|needs_check|snippets?|조각|결과가 비어|결과가 없어|주어진 자료|입력 자료|구성요소|지시문",
    re.IGNORECASE,
)

# 학교 자료 검색에서 이 점수(코사인 유사도) 이상인 조각만 쓴다. 실제 임베딩으로 잰 값(2026-12-06):
# 관련 조각 0.37~0.52, 인사·잡담·관계없는 질문 0.15~0.30. 0.15였을 때는 잡담에도 조각이 붙어 LLM이 엉뚱하게 답했다
SNIPPET_MIN_SCORE = 0.35

# 내 기억에 남기지 않을 대화 자체에 대한 문장 (예: "영어로 인사함", "졸업요건을 물음", "이수 내역 없음")
META_FACT_RE = re.compile(
    r"인사함|인사했|인사를|물음|물어봄|물었|질문함|질문했|요청함|요청했|정체를|이수 내역 없|궁금|알고 싶"
)

# 학교 자료에서 답을 찾지 못했을 때의 답
NOT_FOUND_TEXT = (
    "학교 자료에서 찾지 못했어요. 바로가기의 '학과 졸업요건'과 '학사제도 안내'를 확인하거나 "
    '"졸업까지 뭐가 남았어?"처럼 물어봐 주세요.'
)

NOT_FOUND_HEAD = "학교 자료에서 찾지 못했"

# 학생이 관심·계획을 말했을 때의 답 (LLM을 부르지 않는다)
FACT_ACK_TEXT = (
    "좋아요, 기억해 둘게요! 행사·특강 추천에 반영할게요. "
    '졸업요건이 궁금하면 "졸업까지 뭐가 남았어?"처럼 물어봐 주세요.'
)


def useful_facts(slots: dict[str, Any] | None, message: str) -> list[str]:
    """내 기억에 남길 사실: 이번 메시지에서 나온 학생의 관심·계획만.

    이전 대화(봇의 답 포함)에서 다시 뽑힌 문장이나 대화 자체에 대한 문장은 버린다.
    이번 메시지와 낱말이 하나도 겹치지 않으면 이번 메시지에서 나온 사실이 아니라고 본다.
    """
    msg = message.lower()
    kept: list[str] = []
    for f in (slots or {}).get("facts") or []:
        if not f or len(f) > 200 or META_FACT_RE.search(f):
            continue
        words = re.findall(r"[0-9A-Za-z가-힣]{2,}", f)
        if any(w[: max(2, len(w) - 1)].lower() in msg for w in words):
            kept.append(f)
    return kept


def rules_named_in(message: str, rules: list[GradRule]) -> list[GradRule]:
    """질문에 이름이 나온 평가 항목 규정 (예: "3품인증이 뭐야?" → 3품인증).

    이런 항목은 졸업 규정 YAML에 조건과 조항이 있어, 학교 자료 검색보다 정확하다.
    띄어쓰기는 무시하고, 이름 끝의 "인증"은 빼고도 찾는다("3품 인증", "3품").
    """
    msg = re.sub(r"\s+", "", message)
    hits: list[GradRule] = []
    for r in rules:
        if r.kind != "evaluation":
            continue
        name = re.sub(r"\s+", "", str(r.detail.get("name", "")))
        if any(len(k) >= 2 and k in msg for k in {name, name.removesuffix("인증")}):
            hits.append(r)
    return hits


def rule_text(r: GradRule, courses: dict[str, str] | None = None) -> str:
    """평가 항목 규정을 학생에게 보일 한 문장으로 (LLM 없이 쓰는 답, LLM에 주는 자료 조각)."""
    name = str(r.detail.get("name", r.area))
    cond = r.detail.get("condition") or {}
    detail = str(cond.get("detail") or "")
    if cond.get("courses"):  # 지정 과목 성적 조건 (예: 1만라인프로젝트)
        names = ", ".join(f"{c}({(courses or {}).get(c, c)})" for c in cond["courses"])
        detail = f"지정 과목 {names} 중 {cond.get('min_count', 1)}과목 이상 {cond.get('min_grade', '')} 이상"
    head = f"{name}: {detail}" if detail else name
    return f"{head} (근거: {r.article})"


def emit(ev: AgentEvent) -> None:
    get_stream_writer()(ev)


def status(stage: str, text: str) -> None:
    emit(StatusEvent(data=StatusData(stage=stage, text=text)))  # type: ignore[arg-type]


def area_names(rules: list[GradRule]) -> dict[str, str]:
    return {r.area: str(r.detail.get("name", r.area)) for r in rules if r.kind == "credit"}


def name_to_id(rules: list[GradRule]) -> dict[str, str]:
    return {
        str(r.detail.get("name", r.area)): r.area
        for r in rules
        if r.kind == "credit" and r.detail.get("input", True)
    }


def course_names(rules: list[GradRule]) -> dict[str, str]:
    meta = next((r.detail for r in rules if r.kind == "meta"), {})
    return {c["code"]: c["name"] for c in meta.get("courses") or []}


def build(agent: Any) -> Any:
    """agent: InProcessAgent(knowledge, llm, rules)."""

    async def understand(s: State) -> State:
        status("reading", "질문을 이해하는 중")
        ctx = s["ctx"]
        rules = await agent.knowledge.grad_rules(ctx.admission_year) if ctx.admission_year else []
        names = name_to_id(rules)
        parsed: dict[str, Any] | None = None
        prompt = Prompt(
            "chat_understand",
            {
                "today": ctx.now.date().isoformat(),
                "admission_year": ctx.admission_year,
                "areas": names,
                "history": [t.model_dump() for t in s["history"][-12:]],
                "message": s["message"],
            },
        )
        try:
            out = await agent.llm.generate_json("chat_understand", prompt, UnderstandOut, budget=ctx.budget())
            if out is not None:
                parsed = out.model_dump()
        except LLMUnavailable:
            parsed = None
        rule_parsed = parse(s["message"], s["history"], ctx.admission_year, names, course_names(rules))
        if parsed is None:
            parsed = rule_parsed
        else:  # LLM이 빠뜨린 슬롯은 규칙 파서로 보강, 학기 형식 검사
            for k, v in rule_parsed.items():
                if parsed.get(k) in (None, [], "") and v not in (None, []):
                    parsed[k] = v
            if parsed.get("target_semester") and not sem.is_semester(str(parsed["target_semester"])):
                parsed["target_semester"] = rule_parsed.get("target_semester")
        intent = parsed.pop("intent")
        return {
            "rules": rules,
            "intent": intent,
            "slots": parsed,
            "proposals": [],
            "result": {},
            "citations": [],
            "needs_check": [],
            "snippets": [],
            "rule_hits": [],
        }

    async def ask_missing(s: State) -> State:
        ctx, slots, intent = s["ctx"], s["slots"], s["intent"]
        proposals: list[MemoryUpdate] = []
        if slots.get("target_semester"):
            proposals.append(
                MemoryUpdate(
                    category="academic",
                    key="target_semester",
                    value=slots["target_semester"],
                    content=f"목표 졸업 학기 {sem.to_korean(slots['target_semester'])}",
                )
            )
        if slots.get("credits_per_semester"):
            proposals.append(
                MemoryUpdate(
                    category="academic",
                    key="credits_per_semester",
                    value=slots["credits_per_semester"],
                    content=f"학기당 {slots['credits_per_semester']}학점",
                )
            )
        if slots.get("honors"):
            proposals.append(
                MemoryUpdate(
                    category="academic", key="honors", value=True, content="성적우수자 추가 수강(+3학점) 해당"
                )
            )
        if intent in ("set_target", "set_credits"):
            intent = "roadmap"
        missing: list[str] = []
        q = ""
        options: list[str] = []
        if ctx.admission_year is None:
            missing, q = (
                ["admission_year"],
                "학번(입학년도)을 먼저 알려 주세요. 내 기억에서 학번을 입력할 수 있어요.",
            )
        elif not s["rules"]:
            missing = []
        elif not s["transcript"].records and intent in ("diagnose", "roadmap", "courses", "claim"):
            missing = ["transcript"]
            q = "아직 이수 내역이 없어요. 왼쪽 이수 내역 표에 들은 과목이나 영역별 학점을 입력하고 저장해 주세요."
        elif intent in ("roadmap", "courses") and not (slots.get("target_semester") or ctx.target_semester):
            missing = ["target_semester"]
            nxt = sem.next_semester(ctx.now)
            options = [sem.add(nxt, i) for i in range(2, 9)]
            q = "목표 졸업 학기를 알려 주세요. 예: " + sem.to_korean(options[3])
        if missing:
            emit(QuestionEvent(data=QuestionData(missing=missing, text=q, options=options)))  # type: ignore[arg-type]
            if proposals:
                emit(MemoryEvent(data=MemoryData(proposals=proposals)))
            return {
                "done": True,
                "text": q,
                "text_source": "code_text",
                "proposals": proposals,
                "intent": intent,
            }
        return {"proposals": proposals, "intent": intent}

    async def unsupported(s: State) -> State:
        y = s["ctx"].admission_year
        if y is not None and 2016 <= y <= 2026:
            # 지원하는 학번인데 규칙이 비어 있으면 학번 문제가 아니라 졸업 규정 데이터가 아직 적재되지 않은 것이다
            text = f"{y}학번 졸업 규정 데이터가 아직 준비되지 않았어요. 잠시 뒤 다시 물어봐 주시거나 오류 신고로 알려 주세요."
        else:
            text = f"아직 지원하지 않는 학번이에요. 2016~2026학번만 진단할 수 있어요. ({y}학번)"
        status("writing", "답을 쓰는 중")
        emit(TokenEvent(data=TokenData(text=text)))
        return {"done": True, "text": text, "text_source": "code_text"}

    async def run_diagnose(s: State) -> State:
        status("diagnosing", "졸업요건을 진단하는 중")
        d = agent.rules.diagnose(s["transcript"], s["rules"])
        res = dict(s.get("result") or {})
        res["diagnosis"] = d.model_dump(mode="json")
        return {"diagnosis": d, "result": res}

    async def run_roadmap(s: State) -> State:
        ctx, slots = s["ctx"], s["slots"]
        status("planning", "학기별 로드맵을 만드는 중")
        d = s["diagnosis"]
        assert d is not None
        meta = next((r.detail for r in s["rules"] if r.kind == "meta"), {})
        mx = meta.get("max_credits_per_semester") or {"normal": 18, "honors": 21}
        honors = bool(slots.get("honors") or ctx.honors)
        credits = int(slots.get("credits_per_semester") or ctx.credits_per_semester or DEFAULT_CREDITS)
        cap = int(mx["honors"] if honors else mx["normal"])
        res = dict(s["result"])
        notes = []
        if credits > cap:
            notes.append(f"학기당 최대 신청 학점은 {cap}학점이라 {cap}학점으로 계산했어요.")
            credits = cap
        if not slots.get("credits_per_semester") and not ctx.credits_per_semester:
            notes.append(
                f'학기당 {DEFAULT_CREDITS}학점으로 계산했어요. 다르게 하려면 "한 학기 15학점"처럼 말해 주세요.'
            )
        if honors and credits > int(mx["normal"]):
            notes.append("성적우수자 추가 수강(+3학점)은 직전 학기 성적 조건을 직접 확인하세요.")
        target = str(slots.get("target_semester") or ctx.target_semester)
        nxt = sem.next_semester(ctx.now)
        offerings = await agent.knowledge.offerings(nxt)
        rr = agent.rules.build_roadmap(d, target, credits, offerings, s["rules"], nxt)
        res["target"] = target
        if rr.roadmap is not None:
            violations = agent.rules.verify(rr.roadmap, s["transcript"], s["rules"])
            if violations:  # 결정적 배치라 다시 만들지 않는다
                res["infeasible"] = {"conditions": [v.detail for v in violations], "earliest_semester": None}
            else:
                res["roadmap"] = rr.roadmap.model_dump(mode="json")
        else:
            res["infeasible"] = {
                "conditions": rr.infeasible_conditions,
                "earliest_semester": rr.earliest_semester,
            }
        if notes:
            res["credits_note"] = " ".join(notes)
        return {"result": res}

    async def run_claim(s: State) -> State:
        status("checking_claim", "과목 영역을 졸업 규정과 대조하는 중")
        ctx, slots = s["ctx"], s["slots"]
        code, area = str(slots["course_code"]), str(slots["claimed_area"])
        claim = await check_claim(agent.knowledge, agent.llm, ctx, code, area, s["rules"])
        res = dict(s["result"])
        res["claim"] = claim.model_dump(mode="json")
        tr = s["transcript"]
        if claim.verdict == "match":  # 고친 이수 내역으로 다시 진단
            recs = [
                TranscriptRecord(**{**r.model_dump(), "area": area}) if r.course_code == code else r
                for r in tr.records
            ]
            tr = Transcript(records=recs, evaluations=tr.evaluations)
        return {"result": res, "transcript": tr}

    async def retrieve(s: State) -> State:
        status("searching", "학교 자료에서 찾는 중")
        try:
            vec = (await agent.llm.embed([s["message"]], "query"))[0]
            snippets = await agent.knowledge.search(vec, ["grad_rule", "regulation", "notice"], 5)
        except Exception:  # noqa: BLE001
            snippets = []
        snippets = [x for x in snippets if float(x.get("score") or 0) >= SNIPPET_MIN_SCORE]
        # 질문에 나온 평가 항목(3품인증 등)은 졸업 규정을 맨 앞 조각으로 둔다
        hits = rules_named_in(s["message"], s["rules"])
        rule_snips = [
            {
                "doc_type": "grad_rule",
                "text": rule_text(r, course_names(s["rules"])),
                "source_url": r.source_url,
                "score": 1.0,
            }
            for r in hits
        ]
        return {"snippets": rule_snips + snippets, "rule_hits": [r.rule_id for r in hits]}

    def citations_for(s: State) -> list[Citation]:
        by_id = {r.rule_id: r for r in s["rules"]}
        ids: list[str] = list(s.get("rule_hits") or [])
        d = s.get("diagnosis")
        if d is not None:
            ids += [a.rule_id for a in d.areas if a.remaining > 0 or not a.condition_met]
            ids += [r.rule_id for r in d.required_courses if r.status != "done"]
            ids += [e.rule_id for e in d.evaluations if e.status != "met"]
            if not ids:
                ids += [a.rule_id for a in d.areas if a.group == "total"]
        if s["result"].get("roadmap") or s["result"].get("infeasible"):
            ids += [r.rule_id for r in s["rules"] if r.kind == "meta"]
        out: list[Citation] = []
        for c in (s["result"].get("claim") or {}).get("citations") or []:
            out.append(Citation.model_validate(c))
        for i in dict.fromkeys(ids):
            r = by_id.get(i)
            if r:
                out.append(Citation(rule_id=r.rule_id, article=r.article, source_url=r.source_url))
        return out[:12]

    def needs_check_for(s: State) -> list[NeedsCheckItem]:
        d = s.get("diagnosis")
        items: list[NeedsCheckItem] = []
        if d is None:
            return items
        for e in d.evaluations:
            if e.status == "needs_check":
                reason = e.detail or "코드로 판정할 수 없어 직접 확인이 필요해요"
                if "성적" in e.name or e.id == "ten_thousand_lines":
                    reason = f"성적 조건({e.detail})은 직접 확인하세요"
                items.append(NeedsCheckItem(target=f"evaluation:{e.id}", reason=reason))
            elif e.status == "met" and e.department_check:
                items.append(
                    NeedsCheckItem(
                        target=f"evaluation:{e.id}",
                        reason="학생이 입력한 수행 여부로 판정했어요. 학과 확인이 필요해요",
                    )
                )
        for r in d.required_courses:
            if r.status == "unknown":
                items.append(
                    NeedsCheckItem(
                        target=f"course:{r.code}", reason="영역 단위로만 입력해 이수 여부를 알 수 없어요"
                    )
                )
        for a in d.areas:
            if a.needs_check_credit > 0:
                items.append(
                    NeedsCheckItem(
                        target=f"area:{a.area}",
                        reason=f"산학·창업 과목 {ct._n(a.needs_check_credit)}학점은 영역 인정 여부 확인이 필요해요",
                    )
                )
        claim = s["result"].get("claim")
        if claim and claim.get("verdict") == "unverifiable":
            items.append(
                NeedsCheckItem(
                    target=f"course:{claim['course_code']}",
                    reason="규정만으로 판정할 수 없어 학과 확인이 필요해요",
                )
            )
        if "성적우수자" in str(s["result"].get("credits_note") or ""):
            items.append(
                NeedsCheckItem(
                    target="credits_per_semester", reason="성적우수자 추가 수강 조건은 직접 확인하세요"
                )
            )
        return items

    async def explain(s: State) -> State:
        res = s["result"]
        if "diagnosis" in res or "claim" in res or "roadmap" in res or "infeasible" in res:
            infeasible = res.get("infeasible")
            emit(
                ResultEvent(
                    data=ResultData.model_validate(
                        {
                            "diagnosis": res.get("diagnosis"),
                            "roadmap": res.get("roadmap"),
                            "claim": res.get("claim"),
                            "infeasible": InfeasibleData(**infeasible).model_dump() if infeasible else None,
                        }
                    )
                )
            )
        cits = citations_for(s)
        if cits:
            emit(CitationEvent(data=CitationData(items=cits)))
        nc = needs_check_for(s)
        if nc:
            emit(NeedsCheckEvent(data=NeedsCheckData(items=nc)))
        status("writing", "설명을 쓰는 중")
        names = area_names(s["rules"])
        # 관심·계획을 말한 메시지는 기억했다고만 답한다 (LLM을 부르지 않는다)
        ack = s["intent"] == "other" and not res and bool(useful_facts(s.get("slots"), s["message"]))
        if s["intent"] in ("question", "other") and not res:
            if ack:
                code = FACT_ACK_TEXT
            elif s.get("rule_hits"):  # 졸업 규정 문장만 쓴다 (공지 앞부분을 잘라 붙이지 않는다)
                code = " ".join(x["text"] for x in s["snippets"][: len(s["rule_hits"])])
            elif s["snippets"]:
                code = "학교 자료에서 찾은 내용입니다: " + " / ".join(
                    x["text"][:120].replace("\n", " ") for x in s["snippets"][:2]
                )
            elif s["intent"] == "other":  # 인사·잡담 (관련 자료가 관련도 기준을 넘지 못함)
                code = GUIDE_TEXT
            else:
                code = NOT_FOUND_TEXT
        else:
            code = ct.compose(res, names)
        snippet_text = " ".join(str(x.get("text", "")) for x in s["snippets"])
        allowed = nums(
            json.dumps(res, ensure_ascii=False)
            + json.dumps([c.model_dump() for c in cits], ensure_ascii=False)
        )
        allowed |= nums(code) | nums(s["message"])
        # 학교 자료에 적힌 숫자(학번, 날짜 등)는 그 자료로 답할 때 써도 된다
        allowed |= nums(snippet_text)
        text, source = "", "code_text"
        if res:  # 진단·로드맵·정정 결과 설명
            prompt = Prompt(
                "chat",
                {
                    "message": s["message"],
                    "result_json": res,
                    "citations_json": [c.model_dump() for c in cits],
                    "needs_check_json": [n.model_dump() for n in nc],
                    "snippets_json": [x["text"][:500] for x in s["snippets"]],
                },
            )
        else:  # 계산 결과 없이 학교 자료로 답하는 질문 (공지 날짜·제도 설명 등)
            prompt = Prompt(
                "chat_docs",
                {"message": s["message"], "snippets_json": [x["text"][:500] for x in s["snippets"]]},
            )
        parts: list[str] = []
        # 설명할 결과도 학교 자료도 없으면(인사·잡담·자료 밖 질문) LLM을 부르지 않는다. 부르면 지시문을 그대로 말해 버린다
        if res or (s["snippets"] and not ack):
            try:
                left = EXPLAIN_DEADLINE_S - (time.monotonic() - s.get("started", time.monotonic()))
                async with asyncio.timeout(max(left, 1.0)):
                    async for tok in agent.llm.stream_text("chat", prompt, budget=s["ctx"].budget()):
                        parts.append(tok)
                        emit(TokenEvent(data=TokenData(text=tok)))
                text = "".join(parts).strip()
                # 답을 한 뒤 "학교 자료에서 찾지 못했어요."를 덧붙인 경우 그 문장만 뺀다 (화면에는 다시 보낸다)
                trimmed = False
                if not res and NOT_FOUND_HEAD in text and not text.startswith(NOT_FOUND_HEAD):
                    text = re.sub(NOT_FOUND_HEAD + r"[^.!?]*[.!?]?", "", text).strip()
                    trimmed = True
                bad = sorted(nums(text) - allowed)
                quoted = re.findall(r"\[([^\]]+)\]", text)
                bad_quote = [
                    q
                    for q in quoted
                    if not any(q in c.article or q == c.rule_id for c in cits)
                    and f"[{q}]" not in snippet_text
                ]  # 공지 제목의 [한국장학재단] 같은 표기는 자료에 있으면 그대로 써도 된다
                leaked = INTERNAL_RE.search(text)
                if not res and text.startswith(NOT_FOUND_HEAD):
                    leaked = True  # 코드 글로 바꾼다
                    if s.get("rule_hits"):  # 규정 문장이 있으면 그 문장으로
                        pass
                    elif s["intent"] == "other":  # 인사·잡담에 관계없는 공지가 걸린 경우 → 안내 글
                        code = GUIDE_TEXT
                    else:  # 바로가기 안내
                        code = NOT_FOUND_TEXT
                if (
                    not text or bad or bad_quote or leaked
                ):  # 숫자·인용·내부 용어 검사 실패 → 화면이 덮어쓰도록 다시 보냄
                    status("writing", "결과 글로 다시 쓰는 중")
                    text = ""
                else:
                    source = "llm"
                    if trimmed:  # 화면이 지우고 뺀 글을 다시 쓰도록 알린다
                        status("writing", "답을 다듬는 중")
                        for i in range(0, len(text), 40):
                            emit(TokenEvent(data=TokenData(text=text[i : i + 40])))
            except (LLMUnavailable, TimeoutError):
                if parts:  # 이미 보낸 LLM 글이 있으면 화면이 지우고 코드 글로 다시 쓰도록 알린다
                    status("writing", "결과 글로 다시 쓰는 중")
                text = ""
        if not text:
            text = code
            for i in range(0, len(text), 40):
                emit(TokenEvent(data=TokenData(text=text[i : i + 40])))
            source = "code_text"
        return {"text": text, "text_source": source, "citations": cits, "needs_check": nc}

    async def propose_memory(s: State) -> State:
        proposals = list(s.get("proposals") or [])
        # 학교 자료를 묻는 질문("~이 뭐야?")에서 뽑힌 사실은 자료 내용이지 학생의 관심이 아니다
        facts = [] if s["intent"] == "question" else useful_facts(s.get("slots"), s["message"])
        for f in facts:
            proposals.append(MemoryUpdate(category="fact", content=f))
        if proposals:
            emit(MemoryEvent(data=MemoryData(proposals=proposals)))
        return {"proposals": proposals}

    def route_missing(s: State) -> str:
        if s.get("done"):
            return "end"
        if not s["rules"]:
            return "unsupported"
        intent = s["intent"]
        if intent == "claim" and s["slots"].get("course_code") and s["slots"].get("claimed_area"):
            return "claim"
        if intent in ("diagnose", "roadmap", "courses"):
            return "diagnose"
        return "retrieve"

    def route_after_diagnose(s: State) -> str:
        return "roadmap" if s["intent"] in ("roadmap", "courses") else "explain"

    def route_after_claim(s: State) -> str:
        return "diagnose" if (s["result"].get("claim") or {}).get("verdict") == "match" else "explain"

    g = StateGraph(State)
    g.add_node("understand", understand)
    g.add_node("ask_missing", ask_missing)
    g.add_node("unsupported", unsupported)
    g.add_node("diagnose", run_diagnose)
    g.add_node("roadmap", run_roadmap)
    g.add_node("claim", run_claim)
    g.add_node("retrieve", retrieve)
    g.add_node("explain", explain)
    g.add_node("propose_memory", propose_memory)
    g.add_edge(START, "understand")
    g.add_edge("understand", "ask_missing")
    g.add_conditional_edges(
        "ask_missing",
        route_missing,
        {
            "end": END,
            "unsupported": "unsupported",
            "claim": "claim",
            "diagnose": "diagnose",
            "retrieve": "retrieve",
        },
    )
    g.add_edge("unsupported", END)
    g.add_conditional_edges("diagnose", route_after_diagnose, {"roadmap": "roadmap", "explain": "explain"})
    g.add_edge("roadmap", "explain")
    g.add_conditional_edges("claim", route_after_claim, {"diagnose": "diagnose", "explain": "explain"})
    g.add_edge("retrieve", "explain")
    g.add_edge("explain", "propose_memory")
    g.add_edge("propose_memory", END)
    return g.compile()


_GRAPHS: dict[int, Any] = {}


async def run_chat(
    agent: Any, ctx: StudentContext, transcript: Transcript, history: list[ChatTurn], message: str
) -> AsyncIterator[AgentEvent]:
    graph = _GRAPHS.get(id(agent))
    if graph is None:
        graph = _GRAPHS[id(agent)] = build(agent)
    state: State = {
        "ctx": ctx,
        "transcript": transcript,
        "history": history,
        "message": message,
        "started": time.monotonic(),
    }
    final: dict[str, Any] = {}
    async for mode, chunk in graph.astream(state, stream_mode=["custom", "values"]):
        if mode == "custom":
            yield chunk
        else:
            final = chunk
    yield FinalEvent(
        data=FinalData(
            text=str(final.get("text") or ""),
            text_source="llm" if final.get("text_source") == "llm" else "code_text",
        )
    )
