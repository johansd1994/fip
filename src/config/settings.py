from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    app_env: str = "local"
    database_url: str = (
        "postgresql+psycopg://fip:change_me_local@127.0.0.1:5432/football"
    )
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )
    # Host names the API answers to. Guards a local API against DNS rebinding.
    allowed_hosts: list[str] = Field(default_factory=lambda: ["127.0.0.1", "localhost"])
    # POST /jobs is refused until this is set; reading a job always works.
    jobs_enabled: bool = False
    # The live worker asks the provider only when this is set.
    live_enabled: bool = False
    api_football_key: SecretStr = SecretStr("")
    api_football_enabled: bool = False
    api_football_daily_budget: int = Field(default=90, ge=0, le=100)
    api_football_per_minute_budget: int = Field(default=8, ge=0, le=10)
    # Of the daily budget, what only the live follow-up may spend (ADR 012).
    # Unset, it shrinks with a budget smaller than itself.
    api_football_live_reserve: int = Field(default=50, ge=0, le=100)
    app_timezone: str = "America/Bogota"

    @model_validator(mode="after")
    def _reserve_fits(self):
        if "api_football_live_reserve" not in self.model_fields_set:
            self.api_football_live_reserve = min(
                self.api_football_live_reserve, self.api_football_daily_budget
            )
        if self.api_football_live_reserve > self.api_football_daily_budget:
            raise ValueError(
                "api_football_live_reserve exceeds api_football_daily_budget"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
