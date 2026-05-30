from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path

from jobmatcher.ai.generation import ArtifactGenerator, GenerationSettings
from jobmatcher.ai.ollama_client import OllamaClient
from jobmatcher.ai.scoring import JobScorer, ScoringSettings
from jobmatcher.config import AppConfig
from jobmatcher.cv.loader import load_cv_document
from jobmatcher.db.repository import Repository
from jobmatcher.models import CVDocument, CandidateJob, EvaluationResult, RunStats
from jobmatcher.sources.factory import build_sources
from jobmatcher.utils.files import ensure_directory, safe_filename, write_text
from jobmatcher.utils.hash import job_fingerprint

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class BatchResult:
    run_id: int
    status: str
    stats: RunStats


def run_batch(
    config: AppConfig,
    forced_job_id: int | None = None,
    dry_run_override: bool | None = None,
    ingest_before_process: bool = True,
) -> BatchResult:
    ensure_directory(config.service.data_dir)
    ensure_directory(config.service.output_dir)

    dry_run = config.runtime.dry_run if dry_run_override is None else dry_run_override

    repository = Repository(config.service.database_path)
    repository.init_schema()
    run_id = repository.start_run(config.search.query, config.search.location)

    stats = RunStats()
    status = "success"
    error_message: str | None = None

    try:
        cv = load_cv_document(config.cv.base_cv_path)
        cv_version_id = repository.upsert_cv_version(cv)

        if ingest_before_process:
            sources = build_sources(config)
            _ingest_jobs(config, repository, sources, stats)

        candidate_limit = min(config.runtime.max_jobs_per_run, config.search.batch_size)
        candidates = _select_candidates(
            repository=repository,
            cv_version_id=cv_version_id,
            model_name=config.ai.model,
            prompt_version=config.ai.prompt_version,
            limit=candidate_limit,
            forced_job_id=forced_job_id,
        )

        if not candidates:
            logger.info("No candidate jobs to process")
            repository.finish_run(run_id, status, stats)
            return BatchResult(run_id=run_id, status=status, stats=stats)

        if config.ai.provider.lower() != "ollama":
            raise ValueError(
                f"Unsupported ai.provider '{config.ai.provider}'. Current implementation supports 'ollama'."
            )

        client = OllamaClient(
            base_url=config.ai.base_url,
            model=config.ai.model,
            timeout_seconds=config.ai.request_timeout_seconds,
        )
        scorer = JobScorer(
            client=client,
            settings=ScoringSettings(
                max_tokens=config.ai.max_scoring_tokens,
                temperature=config.ai.temperature,
            ),
        )
        generator = ArtifactGenerator(
            client=client,
            settings=GenerationSettings(
                max_tokens=config.ai.max_generation_tokens,
                temperature=config.ai.temperature,
            ),
        )

        deadline = datetime.now(timezone.utc) + timedelta(
            minutes=config.runtime.stop_after_minutes
        )
        processed = 0
        for job in candidates:
            if processed >= config.runtime.max_jobs_per_run:
                break
            if datetime.now(timezone.utc) >= deadline:
                logger.info("Stopping run due to configured stop_after_minutes limit")
                break

            try:
                _process_job(
                    config=config,
                    repository=repository,
                    cv_version_id=cv_version_id,
                    scorer=scorer,
                    generator=generator,
                    cv_document=cv,
                    job=job,
                    dry_run=dry_run,
                    stats=stats,
                )
                processed += 1
            except Exception:
                stats.errors += 1
                logger.exception("Failed to process job_id=%s", job.job_id)
                if not config.runtime.continue_on_error:
                    raise

        repository.finish_run(run_id, status, stats)
        return BatchResult(run_id=run_id, status=status, stats=stats)

    except Exception as exc:
        status = "failed"
        error_message = str(exc)
        stats.errors += 1
        logger.exception("Batch run failed")
        repository.finish_run(run_id, status, stats, error_message=error_message)
        return BatchResult(run_id=run_id, status=status, stats=stats)
    finally:
        repository.close()


def _ingest_jobs(
    config: AppConfig,
    repository: Repository,
    sources: list,
    stats: RunStats,
) -> None:
    seen_fingerprints: set[str] = set()

    for source in sources:
        try:
            fetched_jobs = source.fetch_jobs(
                query=config.search.query,
                location=config.search.location,
                max_pages=config.search.max_pages_per_source,
            )
        except Exception:
            logger.exception("Source %s failed during fetch", source.name)
            stats.errors += 1
            if not config.runtime.continue_on_error:
                raise
            continue

        for posting in fetched_jobs:
            fingerprint = job_fingerprint(posting)
            if fingerprint in seen_fingerprints:
                continue
            seen_fingerprints.add(fingerprint)

            job_id, is_new = repository.insert_or_update_job(posting, fingerprint)
            if is_new:
                stats.ingested_new += 1
                logger.debug(
                    "Inserted new job job_id=%s source=%s", job_id, source.name
                )
            else:
                stats.ingested_existing += 1


def _select_candidates(
    repository: Repository,
    cv_version_id: int,
    model_name: str,
    prompt_version: str,
    limit: int,
    forced_job_id: int | None,
) -> list[CandidateJob]:
    if forced_job_id is not None:
        job = repository.get_job_by_id(forced_job_id)
        return [job] if job else []

    return repository.get_unprocessed_jobs(
        cv_version_id=cv_version_id,
        model_name=model_name,
        prompt_version=prompt_version,
        limit=limit,
    )


def _process_job(
    config: AppConfig,
    repository: Repository,
    cv_version_id: int,
    scorer: JobScorer,
    generator: ArtifactGenerator,
    cv_document: CVDocument,
    job: CandidateJob,
    dry_run: bool,
    stats: RunStats,
) -> None:
    if repository.evaluation_exists(
        job_id=job.job_id,
        cv_version_id=cv_version_id,
        model_name=config.ai.model,
        prompt_version=config.ai.prompt_version,
    ):
        stats.skipped_already_evaluated += 1
        return

    evaluation = scorer.score_job(job=job, cv=cv_document)
    repository.save_evaluation(
        job_id=job.job_id,
        cv_version_id=cv_version_id,
        model_name=config.ai.model,
        prompt_version=config.ai.prompt_version,
        evaluation=evaluation,
    )
    stats.evaluated += 1

    if evaluation.score < config.search.min_score_for_generation:
        stats.skipped_below_threshold += 1
        return

    if repository.artifact_exists(
        job_id=job.job_id,
        cv_version_id=cv_version_id,
        generation_version=config.ai.generation_version,
    ):
        stats.skipped_existing_artifact += 1
        return

    if dry_run:
        logger.info(
            "Dry run enabled: skipping artifact generation for job_id=%s", job.job_id
        )
        return

    generated = generator.generate(job=job, cv=cv_document, evaluation=evaluation)
    artifact_paths = _write_artifacts(
        output_dir=config.service.output_dir,
        job=job,
        evaluation=evaluation,
        cv_markdown=generated.cv_markdown,
        cover_letter_markdown=generated.cover_letter_markdown,
        summary_markdown=generated.summary_markdown,
    )

    repository.save_artifact(
        job_id=job.job_id,
        cv_version_id=cv_version_id,
        generation_version=config.ai.generation_version,
        output_dir=artifact_paths["output_dir"],
        cv_path=artifact_paths["cv_path"],
        cover_letter_path=artifact_paths["cover_letter_path"],
        summary_path=artifact_paths["summary_path"],
        source_link_path=artifact_paths["source_link_path"],
        job_snapshot_path=artifact_paths["job_snapshot_path"],
    )
    stats.generated += 1


def _write_artifacts(
    output_dir: str,
    job: CandidateJob,
    evaluation: EvaluationResult,
    cv_markdown: str,
    cover_letter_markdown: str,
    summary_markdown: str,
) -> dict[str, str]:
    company_slug = safe_filename(job.company, max_length=32)
    title_slug = safe_filename(job.title, max_length=40)
    folder_name = f"{job.job_id}_{evaluation.score}_{company_slug}_{title_slug}"
    target_dir = ensure_directory(str(Path(output_dir) / folder_name))

    cv_path = target_dir / "cv_tailored.md"
    cover_letter_path = target_dir / "cover_letter.md"
    summary_path = target_dir / "summary.md"
    source_link_path = target_dir / "source_link.txt"
    job_snapshot_path = target_dir / "job_offer.md"

    snapshot = (
        f"# Job Offer Snapshot\n\n"
        f"- Job ID: {job.job_id}\n"
        f"- Source: {job.source}\n"
        f"- Source Job ID: {job.source_job_id}\n"
        f"- Title: {job.title}\n"
        f"- Company: {job.company}\n"
        f"- Location: {job.location}\n"
        f"- URL: {job.url}\n"
        f"- Posting Date: {job.posting_date or 'unknown'}\n\n"
        f"## Description\n\n{job.description}\n"
    )

    write_text(cv_path, cv_markdown)
    write_text(cover_letter_path, cover_letter_markdown)
    write_text(summary_path, summary_markdown)
    write_text(source_link_path, job.url + "\n")
    write_text(job_snapshot_path, snapshot)

    return {
        "output_dir": str(target_dir),
        "cv_path": str(cv_path),
        "cover_letter_path": str(cover_letter_path),
        "summary_path": str(summary_path),
        "source_link_path": str(source_link_path),
        "job_snapshot_path": str(job_snapshot_path),
    }
