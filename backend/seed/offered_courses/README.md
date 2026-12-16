# 개설강좌 CSV (README 11.3)

킹고인포 개설강좌는 로그인이 필요해 크롤링하지 않는다. 운영자가 학기마다 공개 자료를 보고 `<학기>.csv`(예: `2027-1.csv`)를 만든다.
열: `code,name,credit,prerequisite`(선수과목은 `;`로 구분). `_template.csv`를 복사해 쓴다.
넣은 뒤 `crawl --group=semester --semester 2027-1` → `process`를 돌리면 `knowledge.offered_courses`에 실린다.
CSV가 없으면 로드맵은 졸업 규정의 교육과정 과목으로 추천한다(README 3.7-3).
