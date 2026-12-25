from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "SentinelIOps"
    environment: str = "development"
    log_level: str = "INFO"

    prometheus_url: str = "http://localhost:9090"
    prometheus_timeout_seconds: float = 10.0

    database_path: str = "sentinelops.db"
    monitor_enabled: bool = False
    monitor_interval_seconds: float = Field(default=60.0, gt=0)

    # Workflow engine. "langgraph" needs the optional langgraph dependency.
    orchestrator_engine: Literal["classic", "langgraph"] = "classic"
    reobserve_delay_seconds: float = Field(default=15.0, ge=0)

    # Remediation and health monitoring allowlists.
    monitored_containers: list[str] = Field(default_factory=list)
    allowed_remediation_containers: list[str] = Field(default_factory=list)
    authorized_approvers: list[str] = Field(default_factory=list)
    docker_restart_timeout_seconds: int = Field(default=10, gt=0)

    # Optional local LLM configuration.
    ollama_enabled: bool = False
    ollama_diagnostic_enabled: bool = False
    ollama_runbook_enabled: bool = True
    ollama_base_url: str = "http://172.25.160.1:11434"
    ollama_model: str = "qwen3.5:2b"
    ollama_timeout_seconds: float = Field(default=90.0, gt=0)
    ollama_num_predict: int = Field(default=1000, gt=0)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
