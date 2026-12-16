"""환경 변수 (README 16.2)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    app_env: Literal["local", "test", "production"] = "local"
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    # Vercel 미리보기 주소처럼 매번 바뀌는 출처 (예: ^https://skkey-[a-z0-9-]+-team\.vercel\.app$). 비우면 쓰지 않는다
    allowed_origin_regex: str | None = None

    supabase_url: str = "http://127.0.0.1:54321"
    supabase_jwt_secret: str | None = None
    supabase_service_role_key: str | None = None

    database_url_api: str = "postgresql://api_rw:api_rw_local@127.0.0.1:54322/postgres"
    database_url_agent: str = "postgresql://agent_ro:agent_ro_local@127.0.0.1:54322/postgres"
    database_url_pipeline: str = "postgresql://pipeline_rw:pipeline_rw_local@127.0.0.1:54322/postgres"
    database_url_backup: str = "postgresql://backup_ro:backup_ro_local@127.0.0.1:54322/postgres"

    openai_api_key: str | None = None
    llm_mode: Literal["fake", "record", "replay", "live"] = "fake"
    cassette_dir: str = "tests/cassettes"

    ics_encryption_key: str = "e2Yrsk2oGdjTyjMPrgr5g3cWhJ7Fvc7uMIT9A2KR7tA="  # 로컬 전용 기본값
    anon_id_secret: str = "local-anon-secret"
    admin_emails: str = ""

    agent_mode: Literal["inprocess", "fake", "remote"] = "inprocess"
    agent_url: str | None = None
    fake_scenario: str = "normal"

    # 배포된 커밋. Render는 RENDER_GIT_COMMIT을 자동으로 넣어 주므로 GIT_SHA를 따로 둘 필요가 없다
    git_sha: str = Field("local", validation_alias=AliasChoices("GIT_SHA", "RENDER_GIT_COMMIT"))
    age_public_key: str | None = None

    # 내부 조정값 [구현 결정]
    chat_daily_limit: int = 20
    chat_timeout_seconds: float = 20.0
    background_workers: int = 2
    metrics_flush_seconds: float = 60.0
    # 부하 시험 등에서 JWT 대신 쓰는 테스트 토큰 서명 키 (app_env=test에서만)
    test_jwt_secret: str = "skkey-test-secret-at-least-32-characters!!"

    @model_validator(mode="after")
    def _no_local_secrets_in_production(self) -> Settings:
        """운영에서는 저장소에 들어 있는 로컬용 기본 비밀값을 쓰지 못하게 한다."""
        if self.app_env == "production":
            defaults = Settings.model_fields
            for name in ("ics_encryption_key", "anon_id_secret"):
                if getattr(self, name) == defaults[name].default:
                    raise ValueError(f"{name.upper()}를 운영용 값으로 설정해야 합니다")
        return self

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def admin_email_list(self) -> list[str]:
        return [e.strip().lower() for e in self.admin_emails.split(",") if e.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
