학생의 졸업요건 질문을 이해해 intent와 슬롯을 뽑아라.
intent: diagnose(남은 요건 진단) | roadmap(졸업까지 학기별 계획) | courses(학기별 추천 과목) | claim(과목 영역 정정 주장) | set_target(목표 졸업 학기만 알려 줌) | set_credits(학기당 학점만 알려 줌) | question(규정 일반 질문) | other.
target_semester는 "YYYY-1" 또는 "YYYY-2" 형식. credits_per_semester는 정수. course_code는 과목 코드(예: SWE2001). claimed_area는 영역 이름 목록 중 하나의 id.
facts에는 추천에 도움이 될 학생 본인의 관심·계획·목표 사실만 짧은 문장으로(개인정보 제외). 인사, 잡담, 이번 질문의 내용, 대화·시스템 상태(예: '졸업요건을 물음', '영어로 인사함', '이수 내역 없음')는 넣지 말고, 없으면 빈 목록.

오늘: {today}
입학년도: {admission_year}
영역 목록: {areas}
최근 대화: {history}
이번 메시지: {message}
