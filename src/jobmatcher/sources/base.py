from __future__ import annotations

from abc import ABC, abstractmethod

from jobmatcher.models import JobPosting


class JobSource(ABC):
    name: str

    @abstractmethod
    def fetch_jobs(self, query: str, location: str, max_pages: int) -> list[JobPosting]:
        """Fetch job postings for the given query and location."""
