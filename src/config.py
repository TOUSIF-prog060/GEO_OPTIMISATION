"""Load secrets from .env and project config from configs/*.yaml into typed objects."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, model_validator

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = ROOT_DIR / "configs" / "beauty_india.yaml"


class Brand(BaseModel):
    name: str
    is_target: bool = False
    aliases: list[str] = Field(min_length=1)


class ProviderConfig(BaseModel):
    name: str
    model: str
    enabled: bool = True
    timeout_s: float = 60.0
    price_input_per_mtok: float | None = None
    price_output_per_mtok: float | None = None
    price_per_request: float | None = None


class AnalysisConfig(BaseModel):
    """LLM used as a tool (labelling, drafting) — not one of the engines being measured."""

    model: str = "gpt-5-mini"
    timeout_s: float = 60.0
    embedding_model: str = "text-embedding-3-small"  # 1536 dims, matches vector(1536)


class ProjectConfig(BaseModel):
    project: str
    market: str
    language: str
    brands: list[Brand]
    providers: list[ProviderConfig]
    analysis: AnalysisConfig = AnalysisConfig()

    @model_validator(mode="after")
    def _exactly_one_target(self) -> ProjectConfig:
        targets = [b for b in self.brands if b.is_target]
        if len(targets) != 1:
            raise ValueError(f"Expected exactly one target brand, found {len(targets)}")
        return self

    @property
    def target(self) -> Brand:
        return next(b for b in self.brands if b.is_target)

    @property
    def competitors(self) -> list[Brand]:
        return [b for b in self.brands if not b.is_target]

    def provider(self, name: str) -> ProviderConfig:
        for p in self.providers:
            if p.name == name:
                return p
        raise KeyError(f"Provider '{name}' not in config")


class Settings(BaseModel):
    supabase_db_url: str | None = None
    perplexity_api_key: str | None = None
    openai_api_key: str | None = None
    gemini_api_key: str | None = None
    # Supabase Auth: the API checks each sign-in token with the auth server.
    supabase_url: str | None = None
    supabase_publishable_key: str | None = None
    # Browser origins allowed to call the API (comma-separated in CORS_ORIGINS).
    cors_origins: list[str] = ["http://localhost:3100", "http://127.0.0.1:3100"]
    app_env: str = "development"
    # Off: no sign-in, everyone is the local owner (local use, demos). Turn on for any
    # deployment other people can reach.
    auth_required: bool = False
    project: ProjectConfig

    def require(self, field: str) -> str:
        """Return a secret, or raise a clear error if it is not set."""
        value = getattr(self, field)
        if not value:
            raise RuntimeError(f"{field.upper()} is not set. Add it to .env (see .env.example).")
        return value


def load_project_config(path: Path | str = DEFAULT_CONFIG_PATH) -> ProjectConfig:
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return ProjectConfig.model_validate(data)


def _flag(raw: str | None) -> bool:
    return (raw or "").strip().lower() in {"1", "true", "yes", "on"}


def _origins(raw: str | None) -> list[str]:
    if not raw:
        return ["http://localhost:3100", "http://127.0.0.1:3100"]
    return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]


@lru_cache
def get_settings(config_path: str = str(DEFAULT_CONFIG_PATH)) -> Settings:
    load_dotenv(ROOT_DIR / ".env")
    return Settings(
        supabase_db_url=os.getenv("SUPABASE_DB_URL") or None,
        perplexity_api_key=os.getenv("PERPLEXITY_API_KEY") or None,
        openai_api_key=os.getenv("OPENAI_API_KEY") or None,
        gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
        supabase_url=(os.getenv("SUPABASE_URL") or os.getenv("NEXT_PUBLIC_SUPABASE_URL") or None),
        supabase_publishable_key=(
            os.getenv("SUPABASE_PUBLISHABLE_KEY")
            or os.getenv("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY")
            or None
        ),
        cors_origins=_origins(os.getenv("CORS_ORIGINS")),
        app_env=os.getenv("APP_ENV", "development"),
        auth_required=_flag(os.getenv("AUTH_REQUIRED")),
        project=load_project_config(config_path),
    )
