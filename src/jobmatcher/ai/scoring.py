from __future__ import annotations

from dataclasses import dataclass
import logging

from jobmatcher.ai.json_tools import JsonParseError, parse_json_object
from jobmatcher.ai.ollama_client import OllamaClient
from jobmatcher.models import CVDocument, CandidateJob, EvaluationResult

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ScoringSettings:
    max_tokens: int
    temperature: float


class JobScorer:
    def __init__(self, client: OllamaClient, settings: ScoringSettings) -> None:
        self.client = client
        self.settings = settings

    def score_job(self, job: CandidateJob, cv: CVDocument) -> EvaluationResult:
        system_prompt = (
            "You are an expert technical recruiter and career coach. "
            "Evaluate candidate fit to a job posting strictly and honestly. "
            "Return only JSON."
        )

        user_prompt = f"""
Evaluate this CV against this job posting.

Scoring rubric:
- 1-3: weak fit
- 4-5: partial fit with major gaps
- 6-7: promising fit but notable gaps
- 8-10: strong fit with realistic success chance

Output JSON schema:
{{
  "score": <integer 1..10>,
  "fit_summary": "<short paragraph>",
  "strengths": ["..."],
  "gaps": ["..."],
  "recommendation": "<clear go/no-go recommendation>",
  "reasoning": "<brief but concrete rationale>"
}}

CV MARKDOWN:
{cv.content_markdown}

JOB POSTING:
Title: {job.title}
Company: {job.company}
Location: {job.location}
URL: {job.url}
Description:
{job.description}
""".strip()

        raw = self.client.chat(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_tokens=self.settings.max_tokens,
            temperature=self.settings.temperature,
            response_json=True,
        )

        payload = self._parse_payload(raw)
        score = _clamp_score(payload.get("score"))

        return EvaluationResult(
            score=score,
            fit_summary=_as_string(payload.get("fit_summary")),
            strengths=_as_str_list(payload.get("strengths")),
            gaps=_as_str_list(payload.get("gaps")),
            recommendation=_as_string(payload.get("recommendation")),
            reasoning=_as_string(payload.get("reasoning")),
            raw_model_output=raw,
        )

    def _parse_payload(self, raw: str) -> dict:
        try:
            return parse_json_object(raw)
        except JsonParseError as exc:
            logger.error("Failed to parse scorer JSON response: %s", exc)
            raise


def _clamp_score(value: object) -> int:
    if isinstance(value, bool):
        return 1
    if isinstance(value, (int, float)):
        score = int(round(float(value)))
    elif isinstance(value, str) and value.strip().isdigit():
        score = int(value.strip())
    else:
        score = 1
    return max(1, min(10, score))


def _as_string(value: object) -> str:
    if isinstance(value, str):
        return value.strip()
    return ""


def _as_str_list(value: object) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []
