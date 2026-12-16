"""시연 계정(demo@g.skku.edu)을 실제 OTP 흐름으로 만들고 데이터를 채운다. 백엔드(localhost:8000)가 떠 있어야 한다.

운영자 권한은 백엔드의 ADMIN_EMAILS에 demo@g.skku.edu가 있을 때 붙는다(docker-compose 기본값).
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, datetime, timedelta, timezone

import httpx

sys.path.insert(0, os.path.dirname(__file__))
from supabase_login import login  # noqa: E402

API = os.environ.get("API_URL", "http://localhost:8000/api/v1")
EMAIL = os.environ.get("DEMO_EMAIL", "demo@g.skku.edu")
KST = timezone(timedelta(hours=9))


def kst(days: int, hour: int, minute: int = 59) -> str:
    d = (datetime.now(KST) + timedelta(days=days)).replace(hour=hour, minute=minute, second=0, microsecond=0)
    return d.isoformat()


def main() -> None:
    tok = login(EMAIL)["access_token"]
    c = httpx.Client(base_url=API, headers={"Authorization": f"Bearer {tok}"}, timeout=60)
    if not c.get("/me").json()["onboarded"]:
        c.post("/me/onboarding", json={"consent": True, "student_no": "2024312345",
                                       "interests": ["AI·머신러닝", "웹·앱 개발", "연구·대학원"]}).raise_for_status()
    rec = lambda code, cr, sem, area: {"course_code": code, "credit": cr, "semester": sem, "area": area}  # noqa: E731
    area = lambda a, cr: {"credit": cr, "area": a}  # noqa: E731
    c.put("/transcript", json={"records": [
        rec("TBD-DS01", 3, "2024-1", "ds"), rec("SWE2020", 2, "2024-1", "major_adv"), rec("TBD-DS02", 3, "2024-2", "ds"),
        rec("SWE2015", 3, "2024-2", "major_core"), rec("SWE2019", 3, "2024-2", "major_adv"), rec("SWE2001", 3, "2025-1", "major_core"),
        rec("SWE2021", 2, "2025-1", "major_lab"), rec("SWE2026", 3, "2025-1", "major_adv"), rec("SWE2016", 3, "2025-2", "major_core"),
        rec("SWE3005", 3, "2025-2", "major_core"), rec("SWE2003", 3, "2025-2", "major_adv"),
        area("lib_leadership", 2), area("lib_classics", 3), area("lib_comm", 4), area("lib_global", 4), area("lib_human", 3),
        area("lib_science", 12)], "evaluations": {"three_virtues": {"done": False}, "internship": {"done": False}}}).raise_for_status()
    titles = {t["title"] for t in c.get("/tasks").json()["items"]}
    for title, kind, due, minutes in [("소프트웨어공학개론 팀 프로젝트 중간 보고서", "assignment", kst(2, 23), 180),
                                       ("운영체제 퀴즈 3", "quiz", kst(1, 23), None),
                                       ("컴퓨터네트웍개론 7주차 강의", "lecture", kst(1, 23), None),
                                       ("데이터베이스개론 과제 2", "assignment", kst(5, 23), None)]:
        if title not in titles:
            c.post("/tasks", json={"title": title, "kind": kind, "due_at": due, "estimated_minutes": minutes}).raise_for_status()
    c.put("/me/settings", json={"kind_order": ["lecture", "quiz", "assignment", "exam", "other"],
                                "settings_text": "AI 특강 위주로 보여 줘. 게임은 빼 줘. AI 연구실에 가 보고 싶어"}).raise_for_status()
    if not c.get("/graduation/history").json()["items"]:
        c.post("/graduation/chat", json={"message": "졸업까지 뭐가 남았어?"})
    if c.get("/me").json()["role"] == "admin":
        now = datetime.now(UTC)
        upcoming = [n for n in c.get("/admin/notices").json()["items"]
                    if n["deadline"] and datetime.fromisoformat(n["deadline"].replace("Z", "+00:00")) > now]
        for n in sorted(upcoming, key=lambda n: n["deadline"])[:2]:
            c.put(f"/admin/must-know/{n['notice_id']}", json={"must_from": (now - timedelta(hours=1)).isoformat(),
                                                              "must_to": n["deadline"]}).raise_for_status()
    me = c.get("/me").json()
    print(f"시연 계정 준비: {me['email']} ({me['role']}, {me['admission_year']}학번)")


if __name__ == "__main__":
    main()
