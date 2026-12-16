"""M-01 평가용 i-Campus(Canvas) 형식 ICS 스냅샷과 정답 100건을 만든다.

정답(answers.csv)은 파서를 거치지 않고 일정을 정의한 값에서 바로 쓴다(마감 = DTEND, 없으면 DTSTART,
하루 종일이면 그날 23:59 KST). 실제 i-Campus 스냅샷을 받으면 이 파일 대신 그 스냅샷과 화면 대조 정답을 넣는다.
"""

from __future__ import annotations

import csv
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
UTC = timezone.utc
HERE = Path(__file__).parent
BASE = datetime(2026, 11, 2, tzinfo=KST)  # 월요일
COURSES = ["소프트웨어공학개론_SWE3002_41", "운영체제_SWE3004_42", "자료구조개론_SWE2015_41", "데이터베이스개론_SWE3003_41"]


def fmt_utc(d: datetime) -> str:
    return d.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def main() -> None:
    rnd = random.Random(20261112)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Instructure//Canvas//KO", "X-WR-CALNAME:i-Campus 캘린더",
             "BEGIN:VTIMEZONE", "TZID:Asia/Seoul", "BEGIN:STANDARD", "DTSTART:19700101T000000", "TZOFFSETFROM:+0900",
             "TZOFFSETTO:+0900", "END:STANDARD", "END:VTIMEZONE"]
    answers: list[tuple[str, str, str]] = []
    n = 0
    # 1) 과제 40개: DTSTART=DTEND(UTC Z), Canvas assignment UID
    for i in range(40):
        due = BASE + timedelta(days=rnd.randint(0, 60), hours=rnd.choice([9, 12, 18, 23]), minutes=rnd.choice([0, 30, 59]))
        uid = f"event-assignment-{1000 + i}"
        c = rnd.choice(COURSES)
        lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTART:{fmt_utc(due)}", f"DTEND:{fmt_utc(due)}",
                  f"SUMMARY:과제 {i + 1} [{c}]", f"URL:https://canvas.skku.edu/courses/1/assignments/{1000 + i}", "END:VEVENT"]
        answers.append((uid, "assignment", due.strftime("%Y-%m-%d %H:%M")))
        n += 1
    # 2) 퀴즈 20개: TZID 지정 로컬 시각, DTEND 있음(DTEND가 마감)
    for i in range(20):
        start = BASE + timedelta(days=rnd.randint(0, 60), hours=rnd.choice([10, 14, 20]))
        end = start + timedelta(minutes=rnd.choice([30, 60, 90]))
        uid = f"event-quiz-{2000 + i}"
        lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTART;TZID=Asia/Seoul:{start.strftime('%Y%m%dT%H%M%S')}",
                  f"DTEND;TZID=Asia/Seoul:{end.strftime('%Y%m%dT%H%M%S')}", f"SUMMARY:퀴즈 {i + 1} [{rnd.choice(COURSES)}]",
                  "END:VEVENT"]
        answers.append((uid, "quiz", end.strftime("%Y-%m-%d %H:%M")))
        n += 1
    # 3) 하루 종일 시험 10개: DATE 값 → 그날 23:59 KST
    for i in range(10):
        d = (BASE + timedelta(days=rnd.randint(0, 60))).date()
        uid = f"event-calendar-event-exam-{3000 + i}"
        lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTART;VALUE=DATE:{d.strftime('%Y%m%d')}",
                  f"DTEND;VALUE=DATE:{(d + timedelta(days=1)).strftime('%Y%m%d')}",
                  f"SUMMARY:{'중간고사' if i % 2 else '기말고사'} [{rnd.choice(COURSES)}]", "END:VEVENT"]
        answers.append((uid, "exam", f"{d.isoformat()} 23:59"))
        n += 1
    # 4) DTEND 없는 기타 일정 10개
    for i in range(10):
        start = BASE + timedelta(days=rnd.randint(0, 60), hours=rnd.choice([11, 15]), minutes=15)
        uid = f"event-calendar-event-{4000 + i}"
        lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTART:{fmt_utc(start)}", f"SUMMARY:팀 면담 {i + 1}", "END:VEVENT"]
        answers.append((uid, "other", start.strftime("%Y-%m-%d %H:%M")))
        n += 1
    # 5) 반복 강의 2개 × 10주 = 20회차 (RRULE WEEKLY COUNT=10)
    for j, (dow, hh) in enumerate([(0, 23), (3, 18)]):
        start = BASE + timedelta(days=dow, hours=hh, minutes=59)
        uid = f"event-lecture-series-{5000 + j}"
        lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTART;TZID=Asia/Seoul:{start.strftime('%Y%m%dT%H%M%S')}",
                  "RRULE:FREQ=WEEKLY;COUNT=10", f"SUMMARY:주차별 동영상 강의 [{COURSES[j]}]", "END:VEVENT"]
        for w in range(10):
            occ = start + timedelta(weeks=w)
            answers.append((f"{uid}:{occ.isoformat()}", "lecture", occ.strftime("%Y-%m-%d %H:%M")))
            n += 1
    lines.append("END:VCALENDAR")
    assert n == 100
    (HERE / "icampus_snapshot.ics").write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    with open(HERE / "answers.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["external_uid", "kind", "due_kst"])
        w.writerows(answers)
    print(f"wrote {n} events")


if __name__ == "__main__":
    main()
