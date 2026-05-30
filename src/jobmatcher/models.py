from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class JobPosting:
    source: str
    source_job_id: str
    title: str
    company: str
    location: str
    description: str
    url: str
    posting_date: str | None = None
    discovered_at: str | None = None
    raw_payload: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class CVDocument:
    file_path: str
    content_markdown: str
    cv_hash: str
    sections: dict[str, str]


@dataclass(slots=True)
class EvaluationResult:
    score: int
    fit_summary: str
    strengths: list[str]
    gaps: list[str]
    recommendation: str
    reasoning: str
    raw_model_output: str


@dataclass(slots=True)
class GeneratedContent:
    cv_markdown: str
    cover_letter_markdown: str
    summary_markdown: str
    raw_model_output: str


@dataclass(slots=True)
class CandidateJob:
    job_id: int
    source: str
    source_job_id: str
    url: str
    canonical_url: str
    title: str
    company: str
    location: str
    posting_date: str | None
    description: str


@dataclass(slots=True)
class RunStats:
    ingested_new: int = 0
    ingested_existing: int = 0
    evaluated: int = 0
    skipped_already_evaluated: int = 0
    generated: int = 0
    skipped_below_threshold: int = 0
    skipped_existing_artifact: int = 0
    errors: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "ingested_new": self.ingested_new,
            "ingested_existing": self.ingested_existing,
            "evaluated": self.evaluated,
            "skipped_already_evaluated": self.skipped_already_evaluated,
            "generated": self.generated,
            "skipped_below_threshold": self.skipped_below_threshold,
            "skipped_existing_artifact": self.skipped_existing_artifact,
            "errors": self.errors,
        }
