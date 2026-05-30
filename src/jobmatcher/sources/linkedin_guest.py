from __future__ import annotations

from html import unescape
import logging
import re
import time

import requests

from jobmatcher.models import JobPosting
from jobmatcher.sources.base import JobSource

logger = logging.getLogger(__name__)


_LINK_PATTERN = re.compile(r'href="(?P<href>/jobs/view/(?P<id>\d+)/[^"]*)"')
_TITLE_PATTERN = re.compile(r"<h3[^>]*>(?P<title>.*?)</h3>", re.DOTALL)
_COMPANY_PATTERN = re.compile(r"<h4[^>]*>(?P<company>.*?)</h4>", re.DOTALL)
_TAG_PATTERN = re.compile(r"<[^>]+>")


class LinkedInGuestSource(JobSource):
    """Optional scraping-style fallback source.

    Keep disabled by default. This adapter uses public guest endpoints and may still
    violate platform terms depending on your usage.
    """

    name = "linkedin_guest"

    def __init__(
        self, request_delay_seconds: float = 1.5, timeout_seconds: int = 30
    ) -> None:
        self.request_delay_seconds = request_delay_seconds
        self.timeout_seconds = timeout_seconds

    def fetch_jobs(self, query: str, location: str, max_pages: int) -> list[JobPosting]:
        jobs: list[JobPosting] = []
        seen_ids: set[str] = set()

        for page in range(max_pages):
            start = page * 25
            listing_html = self._fetch_listing_page(query, location, start)
            if not listing_html:
                break

            candidates = list(_LINK_PATTERN.finditer(listing_html))
            if not candidates:
                break

            for match in candidates:
                job_id = match.group("id")
                if job_id in seen_ids:
                    continue
                seen_ids.add(job_id)

                path = match.group("href")
                job_url = f"https://www.linkedin.com{path}"
                posting_html = self._fetch_job_posting(job_id)
                title = _extract_first(posting_html, _TITLE_PATTERN) or "Unknown title"
                company = (
                    _extract_first(posting_html, _COMPANY_PATTERN) or "Unknown company"
                )
                description = _strip_html(posting_html)

                jobs.append(
                    JobPosting(
                        source=self.name,
                        source_job_id=job_id,
                        title=title,
                        company=company,
                        location=location,
                        description=description,
                        url=job_url,
                        posting_date=None,
                        raw_payload={"job_id": job_id},
                    )
                )
                time.sleep(self.request_delay_seconds)

            time.sleep(self.request_delay_seconds)

        logger.info("LinkedIn guest source returned %s jobs", len(jobs))
        return jobs

    def _fetch_listing_page(self, query: str, location: str, start: int) -> str:
        response = requests.get(
            "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search",
            params={
                "keywords": query,
                "location": location,
                "start": str(start),
            },
            timeout=self.timeout_seconds,
        )
        if response.status_code >= 400:
            logger.warning(
                "LinkedIn guest listing request failed at start=%s: HTTP %s",
                start,
                response.status_code,
            )
            return ""
        return response.text

    def _fetch_job_posting(self, job_id: str) -> str:
        response = requests.get(
            f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}",
            timeout=self.timeout_seconds,
        )
        if response.status_code >= 400:
            logger.warning(
                "LinkedIn guest posting request failed for %s: HTTP %s",
                job_id,
                response.status_code,
            )
            return ""
        return response.text


def _extract_first(text: str, pattern: re.Pattern[str]) -> str:
    match = pattern.search(text or "")
    if match is None:
        return ""
    return _strip_html(match.group(1))


def _strip_html(value: str) -> str:
    text = _TAG_PATTERN.sub(" ", value or "")
    return unescape(" ".join(text.split()))
