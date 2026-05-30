from __future__ import annotations

import logging

import requests

from jobmatcher.models import JobPosting
from jobmatcher.sources.base import JobSource

logger = logging.getLogger(__name__)


class JSearchSource(JobSource):
    name = "jsearch"

    def __init__(
        self,
        rapidapi_host: str,
        rapidapi_key: str,
        linkedin_only: bool,
        timeout_seconds: int = 30,
    ) -> None:
        self.rapidapi_host = rapidapi_host
        self.rapidapi_key = rapidapi_key
        self.linkedin_only = linkedin_only
        self.timeout_seconds = timeout_seconds

    def fetch_jobs(self, query: str, location: str, max_pages: int) -> list[JobPosting]:
        if not self.rapidapi_key:
            logger.warning("JSearch source enabled but rapidapi_key is missing; skipping")
            return []

        jobs: list[JobPosting] = []
        headers = {
            "X-RapidAPI-Key": self.rapidapi_key,
            "X-RapidAPI-Host": self.rapidapi_host,
        }

        for page in range(1, max_pages + 1):
            params = {
                "query": f"{query} in {location}",
                "page": str(page),
                "num_pages": "1",
            }
            response = requests.get(
                f"https://{self.rapidapi_host}/search",
                headers=headers,
                params=params,
                timeout=self.timeout_seconds,
            )
            if response.status_code >= 400:
                logger.warning(
                    "JSearch request failed for page %s: HTTP %s",
                    page,
                    response.status_code,
                )
                break

            payload = response.json() or {}
            data_items = payload.get("data") or []
            if not data_items:
                break

            for item in data_items:
                job_url = str(
                    item.get("job_apply_link")
                    or item.get("job_google_link")
                    or ""
                ).strip()
                if not job_url:
                    continue
                if self.linkedin_only and "linkedin.com" not in job_url.lower():
                    continue

                job = JobPosting(
                    source=self.name,
                    source_job_id=str(item.get("job_id") or job_url),
                    title=str(item.get("job_title") or "Unknown title"),
                    company=str(item.get("employer_name") or "Unknown company"),
                    location=str(item.get("job_location") or location),
                    description=str(item.get("job_description") or ""),
                    url=job_url,
                    posting_date=item.get("job_posted_at_datetime_utc"),
                    raw_payload=item,
                )
                jobs.append(job)

        logger.info("JSearch returned %s jobs", len(jobs))
        return jobs
