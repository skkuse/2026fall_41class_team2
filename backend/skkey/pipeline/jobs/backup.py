"""backup: private 스키마 백업 (README 11.6). backup_ro 로그인, pg_dump → age 암호화. 7일 보관은 Actions artifact가 한다."""

from __future__ import annotations

import os
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


async def run(settings: Any, args: Any) -> dict[str, int]:
    if not settings.age_public_key:
        raise RuntimeError("AGE_PUBLIC_KEY가 없습니다")
    for tool in ("pg_dump", "age"):
        if shutil.which(tool) is None:
            raise RuntimeError(f"{tool}이 설치되어 있지 않습니다")
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    target = out_dir / f"private-{stamp}.sql.age"
    dump = subprocess.run(
        [
            "pg_dump",
            "--schema=private",
            "--no-owner",
            "--no-privileges",
            "--enable-row-security",
            "--format=plain",
            settings.database_url_backup,
        ],
        check=True,
        capture_output=True,
        env={**os.environ, "PGCONNECT_TIMEOUT": "10"},
    )
    subprocess.run(["age", "-r", settings.age_public_key, "-o", str(target)], input=dump.stdout, check=True)
    return {"bytes": target.stat().st_size, "tables": dump.stdout.count(b"\nCOPY private.")}
