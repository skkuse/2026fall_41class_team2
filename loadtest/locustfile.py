"""부하 시험 (README 14.1): 100명 동시 — 홈 열기 70%, 할 일 체크 20%, 채팅 10%. 백엔드는 AGENT_MODE=fake.

실행(명령 하나): docker compose run --rm loadtest   (학생 수·시간: USERS=50 DURATION=1m docker compose run --rm loadtest)
docker-compose.yml의 loadtest-api(APP_ENV=test, 메모리 512MB)와 loadtest 서비스가 setup_users.py → locust → summary.py를 차례로 돌린다.
"""

import itertools
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from locust import HttpUser, between, task

TOKENS = Path(__file__).with_name("tokens.txt").read_text().split()
_next = itertools.cycle(TOKENS)


class Student(HttpUser):
    wait_time = between(1, 3)

    def on_start(self) -> None:
        self.h = {"Authorization": f"Bearer {next(_next)}"}
        due = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
        r = self.client.post("/api/v1/tasks", headers=self.h, json={"title": "부하 시험 과제", "kind": "assignment", "due_at": due},
                             name="POST /tasks")
        self.task_id = r.json().get("task_id") if r.ok else None
        self.done = False

    @task(70)
    def home(self) -> None:
        self.client.get("/api/v1/home", headers=self.h, name="GET /home")

    @task(20)
    def check(self) -> None:
        if self.task_id:
            self.done = not self.done
            self.client.patch(f"/api/v1/tasks/{self.task_id}", headers=self.h, json={"status": "done" if self.done else "todo"},
                              name="PATCH /tasks/{id}")

    @task(10)
    def chat(self) -> None:
        with self.client.post("/api/v1/graduation/chat", headers=self.h, json={"message": random.choice(
                ["졸업까지 뭐가 남았어?", "전공 학점 얼마나 남았어?"])}, name="POST /graduation/chat",
                stream=False, catch_response=True) as r:
            if r.status_code == 200 and "event: done" in r.text:
                r.success()
            elif r.status_code == 429:
                r.success()  # 하루 20개 제한은 정상 동작
            else:
                r.failure(f"status {r.status_code}")
