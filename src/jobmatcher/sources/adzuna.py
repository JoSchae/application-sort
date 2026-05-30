from __future__ import annotations

import logging

import requests

from jobmatcher.models import JobPosting
from jobmatcher.sources.base import JobSource

logger = logging.getLogger(__name__)


class AdzunaSource(JobSource):
    name = "adzuna"

    def __init__(
        self,
        country: str,
        app_id: str,
        app_key: str,
        linkedin_only: bool,
        timeout_seconds: int = 30,
    ) -> None:
        self.country = country
        self.app_id = app_id
        self.app_key = app_key
        self.linkedin_only = linkedin_only
        self.timeout_seconds = timeout_seconds

    def fetch_jobs(self, query: str, location: str, max_pages: int) -> list[JobPosting]:
        if not self.app_id or not self.app_key:
            logger.warning(
                "Adzuna source enabled but app_id/app_key are missing; skipping"
            )
            return []

        all_jobs: list[JobPosting] = []
        for page in range(1, max_pages + 1):
            url = f"https://api.adzuna.com/v1/api/jobs/{self.country}/search/{page}"
            params = {
                "app_id": self.app_id,
                "app_key": self.app_key,
                "results_per_page": 50,
                "what": query,
                "where": location,
                "content-type": "application/json",
            }
            response = requests.get(url, params=params, timeout=self.timeout_seconds)
            if response.status_code >= 400:
                logger.warning(
                    "Adzuna request failed for page %s: HTTP %s",
                    page,
                    response.status_code,
                )
                break

            payload = response.json() or {}
            results = payload.get("results") or []
            if not results:
                break

            for item in results:
                job_url = str(
                    item.get("redirect_url") or item.get("adref") or ""
                ).strip()
                if not job_url:
                    continue
                if self.linkedin_only and "linkedin.com" not in job_url.lower():
                    continue

                job = JobPosting(
                    source=self.name,
                    source_job_id=str(item.get("id") or job_url),
                    title=str(item.get("title") or "Unknown title"),
                    company=str(
                        (item.get("company") or {}).get("display_name")
                        or "Unknown company"
                    ),
                    location=str(
                        (item.get("location") or {}).get("display_name") or location
                    ),
                    description=str(item.get("description") or ""),
                    url=job_url,
                    posting_date=item.get("created"),
                    raw_payload=item,
                )
                all_jobs.append(job)

        logger.info("Adzuna returned %s jobs", len(all_jobs))
        return all_jobs
