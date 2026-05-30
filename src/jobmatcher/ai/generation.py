from __future__ import annotations

from dataclasses import dataclass
import logging

from jobmatcher.ai.json_tools import JsonParseError, parse_json_object
from jobmatcher.ai.ollama_client import OllamaClient
from jobmatcher.models import (
    CVDocument,
    CandidateJob,
    EvaluationResult,
    GeneratedContent,
)

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class GenerationSettings:
    max_tokens: int
    temperature: float


class ArtifactGenerator:
    def __init__(self, client: OllamaClient, settings: GenerationSettings) -> None:
        self.client = client
        self.settings = settings

    def generate(
        self, job: CandidateJob, cv: CVDocument, evaluation: EvaluationResult
    ) -> GeneratedContent:
        system_prompt = (
            "You are an expert resume and cover-letter writer. "
            "Rewrite content to fit the target job while staying truthful to the source CV. "
            "Do not invent experience. Return only JSON."
        )

        user_prompt = f"""
Create tailored application assets based on the base CV and job posting.

Return JSON schema:
{{
  "cv_markdown": "<tailored CV markdown>",
  "cover_letter_markdown": "<tailored cover letter markdown>",
  "summary_markdown": "<summary with fit rationale, key strengths, major gaps, and interview prep notes>"
}}

Constraints:
- Language: English
- Keep claims factual and consistent with source CV.
- Emphasize technologies and outcomes relevant to this role.
- In summary, include final recommendation sentence.

EVALUATION SNAPSHOT:
Score: {evaluation.score}
Fit summary: {evaluation.fit_summary}
Strengths: {", ".join(evaluation.strengths)}
Gaps: {", ".join(evaluation.gaps)}
Recommendation: {evaluation.recommendation}

BASE CV MARKDOWN:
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
        cv_markdown = _as_string(payload.get("cv_markdown")) or cv.content_markdown
        cover_letter_markdown = _as_string(payload.get("cover_letter_markdown")) or (
            f"# Cover Letter\n\n"
            f"Dear Hiring Manager,\n\n"
            f"I am writing to express my interest in the {job.title} role at {job.company}.\n\n"
            f"Best regards,\n[Your Name]\n"
        )
        summary_markdown = _as_string(payload.get("summary_markdown")) or (
            f"# Match Summary\n\n"
            f"- Score: {evaluation.score}/10\n"
            f"- Fit summary: {evaluation.fit_summary}\n"
            f"- Recommendation: {evaluation.recommendation}\n"
        )

        return GeneratedContent(
            cv_markdown=cv_markdown,
            cover_letter_markdown=cover_letter_markdown,
            summary_markdown=summary_markdown,
            raw_model_output=raw,
        )

    def _parse_payload(self, raw: str) -> dict:
        try:
            return parse_json_object(raw)
        except JsonParseError as exc:
            logger.error("Failed to parse generator JSON response: %s", exc)
            raise


def _as_string(value: object) -> str:
    if isinstance(value, str):
        return value.strip()
    return ""
