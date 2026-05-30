from pathlib import Path

from jobmatcher.db.repository import Repository
from jobmatcher.models import CVDocument, EvaluationResult, JobPosting
from jobmatcher.utils.hash import job_fingerprint


def test_repository_dedup_and_artifact_idempotency(tmp_path: Path) -> None:
    db_path = tmp_path / "jobs.db"
    repository = Repository(str(db_path))
    repository.init_schema()

    cv = CVDocument(
        file_path=str(tmp_path / "base_cv.md"),
        content_markdown="# CV",
        cv_hash="hash-cv-v1",
        sections={"full_document": "# CV"},
    )
    cv_version_id = repository.upsert_cv_version(cv)

    posting = JobPosting(
        source="adzuna",
        source_job_id="job-1",
        title="Backend Engineer",
        company="Example GmbH",
        location="Berlin",
        description="Build backend services.",
        url="https://www.linkedin.com/jobs/view/123/",
        posting_date="2026-05-29",
    )

    fingerprint = job_fingerprint(posting)
    job_id_1, is_new_1 = repository.insert_or_update_job(posting, fingerprint)
    job_id_2, is_new_2 = repository.insert_or_update_job(posting, fingerprint)

    assert is_new_1 is True
    assert is_new_2 is False
    assert job_id_1 == job_id_2

    evaluation = EvaluationResult(
        score=9,
        fit_summary="Strong fit",
        strengths=["Python"],
        gaps=["None"],
        recommendation="Apply",
        reasoning="Solid overlap",
        raw_model_output="{}",
    )
    repository.save_evaluation(
        job_id=job_id_1,
        cv_version_id=cv_version_id,
        model_name="model-a",
        prompt_version="v1",
        evaluation=evaluation,
    )

    assert (
        repository.evaluation_exists(
            job_id=job_id_1,
            cv_version_id=cv_version_id,
            model_name="model-a",
            prompt_version="v1",
        )
        is True
    )

    repository.save_artifact(
        job_id=job_id_1,
        cv_version_id=cv_version_id,
        generation_version="v1",
        output_dir="/tmp/output",
        cv_path="/tmp/output/cv.md",
        cover_letter_path="/tmp/output/cover.md",
        summary_path="/tmp/output/summary.md",
        source_link_path="/tmp/output/source_link.txt",
        job_snapshot_path="/tmp/output/job_offer.md",
    )

    assert repository.artifact_exists(job_id_1, cv_version_id, "v1") is True

    repository.close()
