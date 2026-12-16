"""공통 경로·쿼리 매개변수."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import Path

from skkey.api.errors import ApiError

Id = Annotated[int, Path(ge=1, le=9223372036854775807)]
ISO_DT = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$"


def parse_dt(v: str | None, name: str) -> datetime | None:
    if v is None:
        return None
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError as e:
        raise ApiError("validation_error", None, {name: "ISO 8601 시각이 아님"}) from e
