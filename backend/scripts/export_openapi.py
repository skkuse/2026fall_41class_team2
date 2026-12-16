"""OpenAPI 명세를 web/openapi.json으로 내보낸다 (웹 타입 생성용)."""

import json
import sys
from pathlib import Path

from skkey.main import create_app

out = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "web" / "openapi.json")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(create_app().openapi(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"wrote {out}")
