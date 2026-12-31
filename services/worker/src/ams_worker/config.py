from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://ams:ams_dev_password@localhost:5433/ams"
    celery_broker_url: str = "redis://localhost:6379/0"

    # Who writes playlist plans. "fake" uses no AI and costs nothing (ADR-0023).
    llm_provider: Literal["fake"] = "fake"

    # Automatic retries of a failing step, after its first attempt.
    job_max_retries: int = Field(default=3, ge=0)
    # Must exceed the longest render (ADR-0008).
    render_visibility_timeout_seconds: int = Field(default=14400, gt=0)
    # How often to look for jobs that need work.
    job_sweep_seconds: float = Field(default=5, gt=0)
    # How long a step may go without a sign of life before another worker takes over.
    job_lease_seconds: float = Field(default=60, gt=0)

    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")


settings = Settings()
