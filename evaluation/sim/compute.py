"""AI 시뮬레이션 사용자 평가 계산 (M-12, M-13).

paths.json: 브라우저에서 실제로 수행·기록한 탐색 경로(행동, 실제 로딩 시간, 화면 글자 수).
가상 사용자 10명은 경로 전략(A1~A3, C1~C2)과 숙련도 배율로 구분한다.
시간 = 행동 기록을 KLM(Card·Moran·Newell 1980) 연산자로 환산한 사람 시간.
"""
import csv
import json
import statistics as st
from pathlib import Path

HERE = Path(__file__).parent
DATE = "2026-12-05"

# ---- KLM 상수 (초) -------------------------------------------------------
K, P, B, H, M = 0.28, 1.1, 0.2, 0.4, 1.35
SCROLL = 1.0          # 휠로 한 화면 내리기 [가정]
HANGUL_KEYS = 2.5     # 한글 1글자당 키 입력 수 [가정]
SCAN_CPS = 40         # 새 화면 훑기 속도(글자/초) [가정]
SCAN_CAP = 20         # 화면 하나 훑는 시간 상한 [가정]
READ_CPS = 12         # LLM 답변 읽기 속도(글자/초) [가정]
LLM_WAIT = 5.0        # 일반 LLM 응답 대기 [가정: 실제로 재지 않음]
SPEED = {"fast": 0.8, "avg": 1.0, "slow": 1.3}

# ---- 가상 사용자 10명 -----------------------------------------------------
PERSONAS = [
    # id, 유형, 숙련도, 학교 홈페이지 전략, SKKEY 전략, 관심 분야(설문용)
    ("p01", "신입생", "avg", "A1", "C1", ["AI·머신러닝", "연구·대학원"]),
    ("p02", "신입생", "fast", "A2", "C1", ["게임·그래픽스", "공모전·해커톤"]),
    ("p03", "신입생", "slow", "A1", "C2", ["웹·앱 개발", "취업·커리어"]),
    ("p04", "신입생", "fast", "A2", "C2", ["보안", "알고리즘·대회"]),
    ("p05", "신입생", "avg", "A1", "C2", ["창업", "봉사·교류"]),
    ("p06", "신입생", "avg", "A2", "C1", ["데이터·클라우드", "임베디드·IoT·로보틱스"]),
    ("p07", "재학생", "fast", "A3", "C2", ["AI·머신러닝", "취업·커리어"]),
    ("p08", "재학생", "avg", "A3", "C1", ["연구·대학원", "데이터·클라우드"]),
    ("p09", "재학생", "slow", "A1", "C2", ["웹·앱 개발", "공모전·해커톤"]),
    ("p10", "재학생", "avg", "A2", "C1", ["보안", "창업"]),
]
STRATEGY = {
    "A1": "메뉴 탐색형: 학교 홈페이지 상단 메뉴로 이동",
    "A2": "검색창형: 학교 홈페이지 통합검색 사용",
    "A3": "학과 홈페이지 우선형: 즐겨찾기한 학과 홈페이지에서 시작",
    "C1": "홈 화면형: SKKEY 홈의 할 일·기한 후보부터 확인",
    "C2": "소식 트리형: SKKEY 사이드바 학교 소식부터 확인",
}

TASKS = {
    "T1": "오늘(12/5)부터 7일 안(12/11까지)에 마감되는 학교·학과 신청 하나와 마감일",
    "T2": "2027학년도 1학기 수강정정(수강신청 확인/변경) 기간",
    "T3": "이번 학기(2026-2) 소프트웨어학과 장학금 신청 마감일",
}
GOLD = {
    "T1": "12/5~12/11 사이에 마감되는 학교·학과 신청이면 정답(원문에서 확인). 예: 2027-1 학부·대학원 연계과정 신청 ~12/11, "
          "경영관 체력증진센터 근로학생 모집 ~12/9, 세아해암학술장학재단 장학생 선발 ~12/7 09:00, 연구논문작품 경비지원 서류 제출 ~12/11",
    "T2": "2027.3.2(화)~3.6(토) 수강신청 확인/변경 — skku.edu 학사일정 2027",
    "T3": "2026-2 학생성공 창의장학생·정용지 창의장학생 신청 마감 2026.11.16(월) 13:00 — cse.skku.edu 학부 공지 [장학]",
}
# 경로별 정답 판정 (원문 대조, 사람이 판정)
JUDGE = {
    "A1-T1": (True, "학교 공지 첫 화면의 근로학생 모집 ~12/9: 기간 안"),
    "A1-T2": (True, "학사일정 2027 탭에서 3/2~3/6 확인"),
    "A1-T3": (False, "소프트웨어융합대학 공지의 사임당장학회(외부 재단, ~10/6)를 답함. 학과 창의장학생 공지는 학과 홈페이지에만 있음"),
    "A2-T1": (True, "통합검색 공지 결과의 세아해암학술장학재단 ~12/7: 기간 안"),
    "A2-T2": (True, "검색 → 추천검색어 학사일정 → 2027 탭에서 확인"),
    "A2-T3": (False, "통합검색은 학칙·뉴스만 보여 주고 학과 공지를 찾지 못해 포기"),
    "A3-T1": (True, "학과 공지 첫 화면의 연구논문작품 경비지원 서류 ~12/11"),
    "A3-T2": (True, "학과 주요일정 달력을 3월로 넘겨 3/2~3/6 확인"),
    "A3-T3": (True, "학과 공지 장학 분류의 창의장학생 11.16(월) 13:00"),
    "C1-T1": (True, "SKKEY 홈 할 일의 연계과정 신청 12/11(금): 클릭 없이 첫 화면"),
    "C1-T2": (True, "SKKEY에 2027-1 일정이 없어 바로가기 → 학교 학사일정에서 확인"),
    "C1-T3": (True, "SKKEY 장학·학과 소식에 없어 바로가기 → 학과 공지에서 확인"),
    "C2-T1": (True, "SKKEY 학교 전체 소식 첫 글 근로학생 모집 ~12/9"),
    "C2-T2": (True, "C1-T2와 같음(바로가기 → 학교 학사일정)"),
    "C2-T3": (True, "C1-T3와 같음(바로가기 → 학과 공지)"),
}
# SKKEY 화면 안에서만 답을 찾았는지 (외부 원문으로 나가지 않음)
INSIDE_SKKEY = {"T1": True, "T2": False, "T3": False}

# ---- 조건 B: 일반 LLM 질문 (웹 검색 없는 범용 LLM의 답) ------------------------
B_QUESTION = {
    ("T1", "신입생"): "성균관대학교에서 이번 주 안에 마감되는 신청 같은 거 있어? 신입생이라 뭘 챙겨야 할지 모르겠어",
    ("T1", "재학생"): "성균관대 이번 주 마감인 학교나 소프트웨어학과 신청 알려줘",
    ("T2", "신입생"): "성균관대학교 2027학년도 1학기 수강정정 기간이 언제야?",
    ("T2", "재학생"): "성대 2027-1 수강신청 확인/변경 기간 날짜 알려줘",
    ("T3", "신입생"): "성균관대 소프트웨어학과 이번 학기 장학금 신청 마감일이 언제야?",
    ("T3", "재학생"): "성대 소프트웨어학과 2026-2학기 학과 장학금 신청 마감 언제임?",
}
B_REPLY = {
    "T1": "죄송하지만 저는 실시간 정보에 접근할 수 없어서 이번 주에 마감되는 성균관대학교 신청 일정을 정확히 알 수 없어요. "
          "학기 말에는 보통 다음 학기 휴학·복학 신청, 장학금 신청, 근로장학생 모집 같은 공지가 많이 올라옵니다. "
          "정확한 마감일은 성균관대학교 홈페이지 공지사항과 학사일정, 소프트웨어학과 홈페이지 공지를 확인해 주세요.",
    "T2": "성균관대학교의 수강신청 확인/변경(수강정정) 기간은 보통 개강 직후 첫 주, 약 5일 정도로 운영됩니다. "
          "2027학년도 1학기는 3월 초 개강이 예상되므로 3월 첫째 주에 진행될 가능성이 높지만, "
          "정확한 날짜는 제가 확인할 수 없으니 학교 홈페이지 학사일정에서 확인해 주세요.",
    "T3": "소프트웨어학과의 이번 학기 장학금 신청 마감일은 제가 실시간으로 확인할 수 없습니다. "
          "학과 장학금은 보통 학기 중 학과 홈페이지 공지사항에 안내되며, 신청 기간이 짧은 경우가 많아요. "
          "cse.skku.edu 공지사항의 장학 분류나 학과 사무실에 문의해 보세요.",
}
# 가상 사용자가 B의 답을 보고 정한 최종 답
B_FINAL = {
    "T1": (None, "실시간 정보가 없다는 답을 받고 포기"),
    "T2": ("2027년 3월 첫째 주쯤", "날짜가 추정이라 오답(정답 3/2~3/6, 정확한 날짜 없음)"),
    "T3": (None, "확인할 수 없다는 답을 받고 포기"),
}


def keys(text):
    return sum(HANGUL_KEYS if "가" <= ch <= "힣" else 1 for ch in text)


def klm(ops, f):
    """행동 기록 → 사람 시간(초)."""
    sec, detail = 0.0, []
    for o in ops:
        op = o["op"]
        if op == "wait":
            s = min(o["ms"] / 1000, 15)
        elif op == "scan":
            s = min(o["chars"] / SCAN_CPS * f, SCAN_CAP)
        elif op == "click":
            s = M * f + P + B
        elif op == "hover":
            s = M * f + P
        elif op == "type":
            s = M * f + P + B + H + keys(o["text"]) * K * f
        elif op == "key":
            s = K * f
        elif op == "scroll":
            s = SCROLL * f
        elif op in ("answer", "give_up"):
            s = M * f
        else:
            raise ValueError(op)
        sec += s
        detail.append((op, round(s, 2), o.get("note", "")))
    return round(sec, 1), detail


def llm_time(question, reply, f):
    s = M * f + P + B + H + keys(question) * K * f  # 질문 쓰기
    s += K * f  # Enter
    s += LLM_WAIT  # 응답 대기 [가정]
    s += len(reply) / READ_CPS * f  # 답 읽기
    s += M * f  # 최종 판단
    return round(s, 1)


def main():
    data = json.loads((HERE / "paths.json").read_text())
    log, ans = data["LOG"], data["ANS"]
    rows = []
    for pid, grp, spd, a, c, _ in PERSONAS:
        f = SPEED[spd]
        for t in ("T1", "T2", "T3"):
            for method, strat in (("school", a), ("skkey", c)):
                key = f"{strat}-{t}"
                sec, _ = klm(log[key], f)
                ok, why = JUDGE[key]
                rows.append(dict(participant=f"sim-{pid}", group=grp, speed=spd, method=method, strategy=strat,
                                 task=t, seconds=sec, correct=int(ok), answer=ans[key] or "(포기)", reason=why,
                                 steps=sum(1 for o in log[key] if o["op"] in ("click", "hover", "type", "key", "scroll"))))
            q = B_QUESTION[(t, grp)]
            fin, why = B_FINAL[t]
            rows.append(dict(participant=f"sim-{pid}", group=grp, speed=spd, method="llm", strategy="B", task=t,
                             seconds=llm_time(q, B_REPLY[t], f), correct=0, answer=fin or "(포기)", reason=why, steps=2))
    return rows


def summarize(rows):
    out = {}
    for m in ("school", "llm", "skkey"):
        rs = [r for r in rows if r["method"] == m]
        out[m] = dict(n=len(rs), mean=st.mean(r["seconds"] for r in rs), min=min(r["seconds"] for r in rs),
                      max=max(r["seconds"] for r in rs), acc=sum(r["correct"] for r in rs) / len(rs))
    return out


# 실행: python3 evaluation/sim/compute.py  → evaluation/baseline/records.csv, evaluation/survey/results.csv,
#       evaluation/sim/runs.csv, evaluation/sim/survey_reasons.csv 를 다시 만든다.


# ---- 만족도 설문 (M-06) ----------------------------------------------------
# 1차(2026-12-05): 모든 가상 사용자가 같은 홈 화면을 봄. 추천 카드가 비어 있었고("이번 주에는 맞는 행사가 없습니다"),
#   오늘의 플랜에는 계정의 학사 마감 1건만 있었음. → M-06 1.75
# 2차(2026-12-06, AI 파트의 추천 카드 수정 후): M-06에 들어가는 q1·q2만 다시 물음. q3·q5는 1차 답을 유지.
#   q1: 가상 사용자마다 자기 과제(PERSONA_TASKS)를 계정에 잠시 넣고 오늘의 플랜을 본 뒤 지움(운영 DB에 남기지 않음).
#   q2: 추천 카드 6장(계정의 관심 분야로 생성)을 보고 답함. 설정을 바꿔도 카드가 다시 만들어지지 않아
#       가상 사용자별 카드는 만들지 못함. → M-06 3.30 (SURVEY_V2)
# 3차(2026-12-06 밤, 설정 변경 시 카드 재생성 수정 후): q2만 다시 물음. q1·q3·q5는 2차 답을 유지.
#   q2: 가상 사용자마다 관심 분야와 '추천에 바라는 점'을 그 사람 것으로 바꾸고, 다시 만들어진 카드를 보고 답함.
#       카드 목록은 cards_m06.json. 측정 후 계정 설정은 원래대로 되돌림.
# q4(졸업요건)는 홈 화면만으로 판단할 수 없어 묻지 않았다. M-06 = (q1+q2)/2 (명세서 정의: 오늘의 플랜·추천 행사).
SURVEY_V1 = {
    #      q1 q2 q3 q5  이유
    "p01": (2, 1, 3, 3, "플랜 1순위가 학부·대학원 연계과정이라 1학년과 무관. 추천 카드 없음. 학사 마감이 모여 있는 건 편함"),
    "p02": (2, 1, 3, 2, "공모전 추천을 기대했는데 카드가 비어 있음. 플랜 항목이 1개뿐이라 순서의 의미가 적음"),
    "p03": (2, 1, 3, 3, "여러 사이트를 돌지 않아도 마감이 보여서 편하지만, 플랜·추천은 내 일과 무관"),
    "p04": (2, 1, 2, 2, "보안·알고리즘 관련 정보가 홈에 하나도 없음. 검색이 더 빠르다고 느낌"),
    "p05": (2, 1, 3, 3, "공지에서 찾은 기한(근로학생 모집)은 유용. 장학 정보가 홈에 바로 안 보임"),
    "p06": (3, 1, 3, 3, "마감순 정리 자체는 할 일을 자주 놓치는 나에게 도움. i-Campus 연동 후에 더 쓸 만할 듯"),
    "p07": (3, 1, 3, 3, "연계과정 신청이 1순위로 보이는 건 3학년인 나에게 의미 있음. 추천은 비어 있음"),
    "p08": (4, 1, 4, 3, "대학원 고민 중이라 연계과정 12/11이 1순위인 게 딱 맞음. 졸업예정 3품인증 기한도 놓칠 뻔함"),
    "p09": (2, 1, 3, 2, "복학생이라 바뀐 일정이 모여 있는 건 좋지만 플랜·추천은 비어 있는 느낌"),
    "p10": (3, 1, 3, 3, "바쁠 때 마감만 빨리 보기에는 괜찮음. 추천 카드는 없음"),
}

# 2차 q1에 쓴 가상 사용자별 과제 (제목, 종류, 오늘부터 며칠 뒤, 마감 시각, 예상 분)
PERSONA_TASKS = {
    "p01": [("프로그래밍기초 과제 5", "과제", 1, "23:59"), ("미적분학 온라인 강의 10주차", "강의", 2, "23:59"), ("일반물리 퀴즈 3", "퀴즈", 3, "18:00")],
    "p02": [("이산수학 과제 3", "과제", 0, "23:59"), ("대학영어 퀴즈", "퀴즈", 2, "12:00")],
    "p03": [("프로그래밍기초 실습 보고서", "과제", 1, "18:00", 180), ("글쓰기 강의 시청", "강의", 1, "23:59"), ("선형대수 중간 퀴즈", "퀴즈", 4, "10:00")],
    "p04": [("자료구조 예습 강의", "강의", 1, "23:59"), ("이산수학 과제 4", "과제", 5, "23:59")],
    "p05": [("대학영어 에세이 제출", "과제", 2, "23:59", 150), ("미적분학 퀴즈 4", "퀴즈", 1, "15:00")],
    "p06": [("일반물리 실험 보고서", "과제", 1, "23:59", 120), ("프로그래밍기초 강의 12주차", "강의", 0, "23:59"), ("이산수학 퀴즈", "퀴즈", 2, "23:59")],
    "p07": [("운영체제 과제 2", "과제", 1, "23:59", 240), ("컴퓨터네트워크 퀴즈", "퀴즈", 2, "23:59")],
    "p08": [("캡스톤 중간 발표 자료", "과제", 3, "18:00", 240), ("데이터베이스 시험", "시험", 6, "10:30")],
    "p09": [("자료구조 과제 6", "과제", 1, "23:59", 180), ("웹프로그래밍 강의 시청", "강의", 1, "23:59")],
    "p10": [("시스템프로그래밍 과제 3", "과제", 2, "23:59", 240), ("알고리즘 퀴즈 5", "퀴즈", 1, "23:59")],
}

SURVEY_V2 = {
    #      q1 q2 q3 q5  이유 (2차)
    "p01": (4, 3, 3, 3, "플랜: 내 과제·강의·퀴즈가 마감순으로 정리돼 도움. 연계과정은 1학년과 무관하지만 맨 뒤라 괜찮음. 추천: Physical AI 스쿨이 AI 관심과 일부 맞음"),
    "p02": (4, 2, 3, 2, "플랜: 오늘 마감 이산수학 과제가 임박으로 맨 위에 와서 바로 보임. 추천: 게임·공모전 관련 카드가 없음"),
    "p03": (3, 3, 3, 3, "플랜: 순서는 맞지만 '오늘 예상 300분'에 며칠 뒤 퀴즈까지 합쳐져 오늘 할 양이 헷갈림. 추천: 현직자 직무 특강이 취업 쪽으로 일부 맞음"),
    "p04": (3, 4, 2, 2, "플랜: 할 일이 2개뿐이라 순서 정리의 효과가 크지 않음. 추천: AI 사이버보안 특강이 보안 관심과 딱 맞음(같은 특강이 두 장)"),
    "p05": (4, 2, 3, 3, "플랜: 내일 오후 미적분 퀴즈가 임박으로 먼저 나와 도움. 추천: 창업·봉사 관련 카드가 없음"),
    "p06": (4, 3, 3, 3, "플랜: 오늘 마감 강의가 맨 위라 무엇부터 할지 바로 정해짐. 추천: 로봇(Physical AI) 스쿨이 임베디드·로보틱스와 맞음"),
    "p07": (4, 4, 3, 3, "플랜: 운영체제 과제(240분)가 먼저 나와 시간 배분에 도움. 추천: AI 보안 직무 특강과 Physical AI 스쿨이 AI·취업 관심과 맞음"),
    "p08": (4, 2, 4, 3, "플랜: 캡스톤 → 연계과정 → DB 시험 순서가 내 상황과 맞음. 추천: 연구·대학원 관련 카드가 없음"),
    "p09": (3, 2, 3, 2, "플랜: 같은 시각 마감인 강의 시청이 180분짜리 과제보다 먼저 나와 우선순위가 아쉬움. 추천: 웹·공모전 관련 카드가 없음"),
    "p10": (4, 4, 3, 3, "플랜: 퀴즈 → 과제 순서로 빨리 훑기 좋음. 추천: 보안 특강이 관심과 맞음"),
}

SURVEY = {
    #      q1 q2 q3 q5  이유 (3차)
    "p01": (4, 3, 3, 3, "플랜: 내 과제·강의·퀴즈가 마감순으로 정리돼 도움. 연계과정은 1학년과 무관하지만 맨 뒤라 괜찮음. 추천: MLOps 스쿨·AI 공부방이 AI 관심과 맞지만 연구·대학원 쪽은 없고 수선포럼·사운드 실험은 무관"),
    "p02": (4, 2, 3, 2, "플랜: 오늘 마감 이산수학 과제가 임박으로 맨 위에 와서 바로 보임. 추천: 게임·그래픽스 카드가 없음. 공모전은 백일장·멘토링 사례 공모전이라 해커톤과 거리가 멂"),
    "p03": (3, 3, 3, 3, "플랜: 순서는 맞지만 '오늘 예상 300분'에 며칠 뒤 퀴즈까지 합쳐져 오늘 할 양이 헷갈림. 추천: 현직자 직무 특강이 취업 쪽으로 맞음. 웹·앱 개발 카드는 없음"),
    "p04": (3, 4, 2, 2, "플랜: 할 일이 2개뿐이라 순서 정리의 효과가 크지 않음. 추천: SK쉴더스 루키즈와 AI 사이버보안 특강이 보안 관심과 딱 맞음. 같은 특강이 두 장, 알고리즘 카드는 없음"),
    "p05": (4, 2, 3, 3, "플랜: 내일 오후 미적분 퀴즈가 임박으로 먼저 나와 도움. 추천: 창업·봉사 카드가 없고 푸드트럭·운동장 대여처럼 관심과 무관한 카드가 섞임"),
    "p06": (4, 4, 3, 3, "플랜: 오늘 마감 강의가 맨 위라 무엇부터 할지 바로 정해짐. 추천: 로봇(Physical AI)·MLOps·반도체 설계 스쿨이 임베디드·데이터 관심과 대체로 맞음"),
    "p07": (4, 4, 3, 3, "플랜: 운영체제 과제(240분)가 먼저 나와 시간 배분에 도움. 추천: MLOps·Physical AI 스쿨과 직무 특강이 AI·취업 관심과 맞음"),
    "p08": (4, 3, 4, 3, "플랜: 캡스톤 → 연계과정 → DB 시험 순서가 내 상황과 맞음. 추천: MLOps 스쿨이 데이터·클라우드와 맞지만 연구·대학원 카드는 없음"),
    "p09": (3, 2, 3, 2, "플랜: 같은 시각 마감인 강의 시청이 180분짜리 과제보다 먼저 나와 우선순위가 아쉬움. 추천: 카드가 2장뿐이고 백일장·멘토링 사례 공모전이라 웹·해커톤과 맞지 않음"),
    "p10": (4, 4, 3, 3, "플랜: 퀴즈 → 과제 순서로 빨리 훑기 좋음. 추천: 루키즈·AI 보안 특강이 보안 관심과 맞음. 같은 특강이 두 장, 창업 카드는 없음"),
}


def write_outputs(out_dir):
    """저장소 evaluation/ 아래 파일을 만든다."""
    out = Path(out_dir)
    rows = main()
    (out / "baseline").mkdir(parents=True, exist_ok=True)
    (out / "survey").mkdir(parents=True, exist_ok=True)
    (out / "sim").mkdir(parents=True, exist_ok=True)
    with open(out / "baseline" / "records.csv", "w", newline="") as fp:
        w = csv.writer(fp, lineterminator="\n")
        w.writerow(["participant", "method", "task", "seconds", "correct", "date"])
        for r in rows:
            w.writerow([r["participant"], r["method"], r["task"], r["seconds"], r["correct"], DATE])
    with open(out / "survey" / "results.csv", "w", newline="") as fp:
        w = csv.writer(fp, lineterminator="\n")
        w.writerow(["participant", "q1", "q2", "q3", "q4", "q5"])
        for pid, (q1, q2, q3, q5, _) in SURVEY.items():
            w.writerow([f"sim-{pid}", q1, q2, q3, "", q5])
    with open(out / "sim" / "runs.csv", "w", newline="") as fp:
        keys_ = ["participant", "group", "speed", "method", "strategy", "task", "seconds", "correct", "steps", "answer", "reason"]
        w = csv.DictWriter(fp, fieldnames=keys_, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in keys_})
    with open(out / "sim" / "survey_reasons.csv", "w", newline="") as fp:
        w = csv.writer(fp, lineterminator="\n")
        w.writerow(["participant", "group", "q1", "q2", "q3", "q5", "reason"])
        grp = {p[0]: p[1] for p in PERSONAS}
        for pid, (q1, q2, q3, q5, why) in SURVEY.items():
            w.writerow([f"sim-{pid}", grp[pid], q1, q2, q3, q5, why])
    return rows


def stats(rows):
    S = summarize(rows)
    pids = [f"sim-{p[0]}" for p in PERSONAS]

    def pmean(m, pid):
        return st.mean(r["seconds"] for r in rows if r["method"] == m and r["participant"] == pid)

    res = {"S": S}
    for base in ("school", "llm"):
        per = [(pmean(base, p) - pmean("skkey", p)) / pmean(base, p) for p in pids]
        res[f"m12_{base}"] = ((S[base]["mean"] - S["skkey"]["mean"]) / S[base]["mean"], min(per), max(per))
    acc = [st.mean(r["correct"] for r in rows if r["method"] == "skkey" and r["participant"] == p) for p in pids]
    res["m13"] = (S["skkey"]["acc"], min(acc), max(acc))
    inside = [r for r in rows if r["method"] == "skkey" and INSIDE_SKKEY[r["task"]]]
    res["m13_inside"] = sum(r["correct"] for r in inside) / sum(1 for r in rows if r["method"] == "skkey")
    m06 = [(v[0] + v[1]) / 2 for v in SURVEY.values()]
    res["m06"] = (st.mean(m06), min(m06), max(m06))
    res["task"] = {t: {m: (st.mean(r["seconds"] for r in rows if r["method"] == m and r["task"] == t),
                           st.mean(r["correct"] for r in rows if r["method"] == m and r["task"] == t))
                       for m in ("school", "llm", "skkey")} for t in ("T1", "T2", "T3")}
    res["m12_task"] = {t: (res["task"][t]["school"][0] - res["task"][t]["skkey"][0]) / res["task"][t]["school"][0]
                       for t in ("T1", "T2", "T3")}
    return res


if __name__ == "__main__":
    r = stats(write_outputs(HERE.parent))
    S = r["S"]
    for m in ("school", "llm", "skkey"):
        v = S[m]
        print(f"{m:7s} 평균 {v['mean']:.1f}초 (최소 {v['min']:.1f} 최대 {v['max']:.1f}) 정답률 {v['acc']:.0%}")
    print("M-12 vs 학교 홈페이지 %.1f%% (참가자별 %.1f%% ~ %.1f%%)" % tuple(x * 100 for x in r["m12_school"]))
    print("M-12 vs 일반 LLM   %.1f%% (참가자별 %.1f%% ~ %.1f%%)" % tuple(x * 100 for x in r["m12_llm"]))
    print("M-13 %.0f%% (SKKEY 화면 안에서만 %.0f%%)" % (r["m13"][0] * 100, r["m13_inside"] * 100))
    print("M-06 %.2f (최소 %.1f 최대 %.1f)" % r["m06"])
