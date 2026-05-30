from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import os
import re
from typing import Any

import yaml

_ENV_PATTERN = re.compile(r"\$\{([A-Z0-9_]+)\}")


@dataclass(slots=True)
class ServiceConfig:
    data_dir: str = "./data"
    database_path: str = "./data/jobs.db"
    output_dir: str = "./outputs/job_matches"
    log_file: str = "./logs/service.log"
    timezone: str = "UTC"


@dataclass(slots=True)
class SearchConfig:
    query: str = "python backend developer"
    location: str = "Germany"
    linkedin_only: bool = True
    min_score_for_generation: int = 8
    batch_size: int = 50
    max_pages_per_source: int = 3
    source_order: list[str] = field(
        default_factory=lambda: ["adzuna", "jsearch", "linkedin_guest"]
    )


@dataclass(slots=True)
class AdzunaSourceConfig:
    enabled: bool = True
    country: str = "de"
    app_id: str = ""
    app_key: str = ""


@dataclass(slots=True)
class JSearchSourceConfig:
    enabled: bool = False
    rapidapi_host: str = "jsearch.p.rapidapi.com"
    rapidapi_key: str = ""


@dataclass(slots=True)
class LinkedInGuestSourceConfig:
    enabled: bool = False
    request_delay_seconds: float = 1.5


@dataclass(slots=True)
class SourcesConfig:
    adzuna: AdzunaSourceConfig = field(default_factory=AdzunaSourceConfig)
    jsearch: JSearchSourceConfig = field(default_factory=JSearchSourceConfig)
    linkedin_guest: LinkedInGuestSourceConfig = field(
        default_factory=LinkedInGuestSourceConfig
    )


@dataclass(slots=True)
class AIConfig:
    provider: str = "ollama"
    base_url: str = "http://127.0.0.1:11434"
    model: str = "qwen2.5:7b-instruct-q4_K_M"
    temperature: float = 0.2
    request_timeout_seconds: int = 180
    max_scoring_tokens: int = 900
    max_generation_tokens: int = 2600
    prompt_version: str = "v1"
    generation_version: str = "v1"


@dataclass(slots=True)
class CVConfig:
    base_cv_path: str = "./config/base_cv.md"


@dataclass(slots=True)
class RuntimeConfig:
    max_jobs_per_run: int = 60
    stop_after_minutes: int = 180
    continue_on_error: bool = True
    dry_run: bool = False


@dataclass(slots=True)
class AppConfig:
    service: ServiceConfig = field(default_factory=ServiceConfig)
    search: SearchConfig = field(default_factory=SearchConfig)
    sources: SourcesConfig = field(default_factory=SourcesConfig)
    ai: AIConfig = field(default_factory=AIConfig)
    cv: CVConfig = field(default_factory=CVConfig)
    runtime: RuntimeConfig = field(default_factory=RuntimeConfig)

    def resolve_relative_paths(self, config_path: Path) -> None:
        base_dir = config_path.parent
        if base_dir.name == "config" and base_dir.parent.exists():
            # Typical layout: project_root/config/config.yaml
            base_dir = base_dir.parent
        self.service.data_dir = _resolve_path(base_dir, self.service.data_dir)
        self.service.database_path = _resolve_path(base_dir, self.service.database_path)
        self.service.output_dir = _resolve_path(base_dir, self.service.output_dir)
        self.service.log_file = _resolve_path(base_dir, self.service.log_file)
        self.cv.base_cv_path = _resolve_path(base_dir, self.cv.base_cv_path)


class ConfigError(ValueError):
    pass


def load_config(config_path: str) -> AppConfig:
    path = Path(config_path)
    if not path.exists():
        raise ConfigError(f"Config file not found: {config_path}")

    with path.open("r", encoding="utf-8") as handle:
        raw_data = yaml.safe_load(handle) or {}

    data = _expand_env(raw_data)

    service = ServiceConfig(**(data.get("service") or {}))
    search = SearchConfig(**(data.get("search") or {}))

    sources_raw = data.get("sources") or {}
    sources = SourcesConfig(
        adzuna=AdzunaSourceConfig(**(sources_raw.get("adzuna") or {})),
        jsearch=JSearchSourceConfig(**(sources_raw.get("jsearch") or {})),
        linkedin_guest=LinkedInGuestSourceConfig(
            **(sources_raw.get("linkedin_guest") or {})
        ),
    )

    ai = AIConfig(**(data.get("ai") or {}))
    cv = CVConfig(**(data.get("cv") or {}))
    runtime = RuntimeConfig(**(data.get("runtime") or {}))

    config = AppConfig(
        service=service,
        search=search,
        sources=sources,
        ai=ai,
        cv=cv,
        runtime=runtime,
    )
    config.resolve_relative_paths(path)

    _validate_config(config)
    return config


def _expand_env(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _expand_env(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand_env(item) for item in value]
    if isinstance(value, str):
        return _expand_env_in_string(value)
    return value


def _expand_env_in_string(value: str) -> str:
    def replacer(match: re.Match[str]) -> str:
        env_name = match.group(1)
        return os.environ.get(env_name, "")

    return _ENV_PATTERN.sub(replacer, value)


def _resolve_path(base_dir: Path, path_value: str) -> str:
    path = Path(path_value)
    if path.is_absolute():
        return str(path)
    return str((base_dir / path).resolve())


def _validate_config(config: AppConfig) -> None:
    if not config.search.query.strip():
        raise ConfigError("search.query cannot be empty")
    if (
        config.search.min_score_for_generation < 1
        or config.search.min_score_for_generation > 10
    ):
        raise ConfigError("search.min_score_for_generation must be in range 1..10")
    if config.runtime.max_jobs_per_run <= 0:
        raise ConfigError("runtime.max_jobs_per_run must be > 0")
    if config.runtime.stop_after_minutes <= 0:
        raise ConfigError("runtime.stop_after_minutes must be > 0")
