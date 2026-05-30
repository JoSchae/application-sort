from __future__ import annotations

import logging

from jobmatcher.config import AppConfig
from jobmatcher.sources.adzuna import AdzunaSource
from jobmatcher.sources.base import JobSource
from jobmatcher.sources.jsearch import JSearchSource
from jobmatcher.sources.linkedin_guest import LinkedInGuestSource

logger = logging.getLogger(__name__)


def build_sources(config: AppConfig) -> list[JobSource]:
    available: dict[str, JobSource] = {}

    if config.sources.adzuna.enabled:
        available["adzuna"] = AdzunaSource(
            country=config.sources.adzuna.country,
            app_id=config.sources.adzuna.app_id,
            app_key=config.sources.adzuna.app_key,
            linkedin_only=config.search.linkedin_only,
        )

    if config.sources.jsearch.enabled:
        available["jsearch"] = JSearchSource(
            rapidapi_host=config.sources.jsearch.rapidapi_host,
            rapidapi_key=config.sources.jsearch.rapidapi_key,
            linkedin_only=config.search.linkedin_only,
        )

    if config.sources.linkedin_guest.enabled:
        logger.warning(
            "linkedin_guest source is enabled. This fallback may violate platform terms depending on usage."
        )
        available["linkedin_guest"] = LinkedInGuestSource(
            request_delay_seconds=config.sources.linkedin_guest.request_delay_seconds
        )

    ordered_sources: list[JobSource] = []
    for source_name in config.search.source_order:
        source = available.get(source_name)
        if source:
            ordered_sources.append(source)

    if not ordered_sources:
        logger.warning(
            "No job sources enabled. Configure at least one source in config.yaml"
        )

    return ordered_sources
