"""locust 결과(result_stats.csv)를 SRS 기준과 비교해 표로 보여준다 (SRS 3.3: 100명 동시, 홈 P95 3초 이하).

사용: python loadtest/summary.py [result_stats.csv 경로]
"""

import csv
import sys
from pathlib import Path

path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("result_stats.csv")
rows = list(csv.DictReader(path.open(encoding="utf-8")))


def num(row: dict[str, str], key: str) -> float:
    try:
        return float(row.get(key) or 0)
    except ValueError:
        return 0.0


print(f"{'요청':<26}{'요청 수':>8}{'실패':>6}{'중앙값ms':>10}{'P95 ms':>9}{'P99 ms':>9}{'초당':>8}")
for r in rows:
    print(
        f"{r['Name']:<26}{int(num(r, 'Request Count')):>8}{int(num(r, 'Failure Count')):>6}"
        f"{num(r, '50%'):>10.0f}{num(r, '95%'):>9.0f}{num(r, '99%'):>9.0f}{num(r, 'Requests/s'):>8.1f}"
    )

home = next((r for r in rows if r["Name"] == "GET /home"), None)
total = next((r for r in rows if r["Name"] == "Aggregated"), None)
if home and total:
    p95 = num(home, "95%")
    fails = int(num(total, "Failure Count"))
    print()
    print(f"홈 P95 {p95:.0f} ms (목표 3000 ms 이하): {'통과' if p95 <= 3000 else '미달'}")
    print(f"전체 실패 {fails}건 (목표 0건): {'통과' if fails == 0 else '미달'}")
