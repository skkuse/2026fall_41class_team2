"""졸업요건 채팅 응답 시간 측정 (SRS 3.3.2: 진행 상태 3초 안, 전체 답변 20초 안).

질문마다 첫 진행 상태(status), 결과(result), 끝(done 또는 error)까지 걸린 시간과 답을 만든 쪽(llm / code_text)을 잰다.
- docker compose 안에서:  docker compose exec -e MAILPIT_URL=http://mail:8025 backend python scripts/chat_latency.py
- 실제 모델로 재려면 .env에 OPENAI_API_KEY와 LLM_MODE=live를 두고 띄운다. 학생 한 명당 하루 질문 한도(CHAT_DAILY_LIMIT, 기본 20)에 주의.
- 배포 사이트:  SKKEY_TOKEN=<로그인한 브라우저의 Authorization 토큰> python scripts/chat_latency.py --api https://skkey-api.onrender.com/api/v1
  (토큰이 있으면 로그인 단계를 건너뛴다. 그 계정의 대화 기록과 하루 질문 수에 남는다.)
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time

import httpx

sys.path.insert(0, os.path.dirname(__file__))
from supabase_login import login  # noqa: E402

QUESTIONS = [
    "졸업까지 뭐가 남았어?",
    "전공 학점 얼마나 남았어?",
    "2028년 2학기에 졸업하려면 학기별로 뭘 들어야 해? 한 학기 18학점",
    "다음 학기에 뭐 들어야 해?",
    "교양은 다 채웠어?",
    "1만라인프로젝트 조건이 뭐야?",
    "인턴십도 졸업요건이야?",
    "산학협력프로젝트는 언제 들어야 돼?",
    "졸업하려면 최소 몇 학기 더 다녀야 해?",
    "전공필수 중에 아직 안 들은 거 알려줘",
]


def p95(values: list[float]) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    return s[min(len(s) - 1, int(round(0.95 * (len(s) - 1))))]


def ask(c: httpx.Client, question: str) -> dict[str, object]:
    t0 = time.monotonic()
    first_status = result = end = None
    end_event, text_source, error = "", "", ""
    with c.stream(
        "POST", "/graduation/chat", json={"message": question}, headers={"Accept": "text/event-stream"}
    ) as r:
        if r.status_code != 200:
            return {"q": question, "http": r.status_code, "error": r.read().decode()[:120]}
        event = ""
        for line in r.iter_lines():
            now = time.monotonic() - t0
            if line.startswith("event:"):
                event = line.split(":", 1)[1].strip()
                if event == "status" and first_status is None:
                    first_status = now
                if event == "result" and result is None:
                    result = now
            elif line.startswith("data:") and event in ("done", "error"):
                data = json.loads(line.split(":", 1)[1])
                end, end_event = now, event
                text_source = data.get("text_source", "")
                error = data.get("code", "") if event == "error" else ""
    return {
        "q": question,
        "http": 200,
        "status_s": first_status,
        "result_s": result,
        "end_s": end,
        "end": end_event,
        "source": text_source,
        "error": error,
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--api", default=os.environ.get("API_URL", "http://localhost:8000/api/v1"))
    p.add_argument("--email", default="demo@g.skku.edu")
    p.add_argument("--label", default="", help="결과 표에 붙일 이름 (예: before, after)")
    args = p.parse_args()

    tok = os.environ.get("SKKEY_TOKEN") or login(args.email)["access_token"]
    rows = []
    with httpx.Client(base_url=args.api, headers={"Authorization": f"Bearer {tok}"}, timeout=60) as c:
        for q in QUESTIONS:
            row = ask(c, q)
            rows.append(row)
            st, end = row.get("status_s"), row.get("end_s")
            print(
                f"{args.label:7} status {st if st is None else f'{st:5.2f}s'}  end {end if end is None else f'{end:5.2f}s'}"
                f"  {row.get('end') or row.get('http')} {row.get('source') or ''} {row.get('error') or ''}  | {q}",
                flush=True,
            )

    ok = [r for r in rows if r.get("http") == 200]
    status = [float(r["status_s"]) for r in ok if r.get("status_s") is not None]
    ends = [float(r["end_s"]) for r in ok if r.get("end_s") is not None]
    print(
        json.dumps(
            {
                "label": args.label,
                "questions": len(rows),
                "status_p95_s": round(p95(status), 2),
                "status_over_3s": sum(s > 3 for s in status),
                "end_median_s": round(statistics.median(ends), 2) if ends else None,
                "end_p95_s": round(p95(ends), 2),
                "over_20s_or_error": sum(1 for r in ok if r.get("end") != "done") + sum(e > 20 for e in ends),
                "llm_answers": sum(r.get("source") == "llm" for r in ok),
                "code_text_answers": sum(r.get("source") == "code_text" for r in ok),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
