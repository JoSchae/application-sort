from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from jobmatcher.db.schema import SCHEMA_SQL
from jobmatcher.models import (
    CVDocument,
    CandidateJob,
    EvaluationResult,
    JobPosting,
    RunStats,
)
from jobmatcher.utils.hash import canonicalize_url


class Repository:
    def __init__(self, db_path: str) -> None:
        path = Path(db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(path)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON;")

    def close(self) -> None:
        self._connection.close()

    def init_schema(self) -> None:
        self._connection.executescript(SCHEMA_SQL)
        self._connection.commit()

    def start_run(self, query: str, location: str) -> int:
        now = _utc_now()
        cursor = self._connection.execute(
            """
            INSERT INTO runs(started_at, status, query_text, location_text)
            VALUES (?, 'running', ?, ?)
            """,
            (now, query, location),
        )
        self._connection.commit()
        return int(cursor.lastrowid)

    def finish_run(
        self,
        run_id: int,
        status: str,
        stats: RunStats,
        error_message: str | None = None,
    ) -> None:
        now = _utc_now()
        self._connection.execute(
            """
            UPDATE runs
            SET finished_at = ?, status = ?, stats_json = ?, error_message = ?
            WHERE id = ?
            """,
            (
                now,
                status,
                json.dumps(stats.as_dict(), sort_keys=True),
                error_message,
                run_id,
            ),
        )
        self._connection.commit()

    def upsert_cv_version(self, cv: CVDocument) -> int:
        row = self._connection.execute(
            "SELECT id FROM cv_versions WHERE cv_hash = ?",
            (cv.cv_hash,),
        ).fetchone()

        self._connection.execute("UPDATE cv_versions SET is_active = 0")

        if row:
            cv_id = int(row["id"])
            self._connection.execute(
                """
                UPDATE cv_versions
                SET file_path = ?, content_markdown = ?, sections_json = ?, is_active = 1
                WHERE id = ?
                """,
                (
                    cv.file_path,
                    cv.content_markdown,
                    json.dumps(cv.sections, sort_keys=True),
                    cv_id,
                ),
            )
            self._connection.commit()
            return cv_id

        cursor = self._connection.execute(
            """
            INSERT INTO cv_versions(cv_hash, file_path, content_markdown, sections_json, created_at, is_active)
            VALUES (?, ?, ?, ?, ?, 1)
            """,
            (
                cv.cv_hash,
                cv.file_path,
                cv.content_markdown,
                json.dumps(cv.sections, sort_keys=True),
                _utc_now(),
            ),
        )
        self._connection.commit()
        return int(cursor.lastrowid)

    def insert_or_update_job(
        self, job: JobPosting, fingerprint: str
    ) -> tuple[int, bool]:
        canonical_url = canonicalize_url(job.url)
        existing = self._connection.execute(
            """
            SELECT id
            FROM jobs
            WHERE fingerprint = ?
               OR (source = ? AND source_job_id = ?)
               OR canonical_url = ?
            LIMIT 1
            """,
            (fingerprint, job.source, job.source_job_id, canonical_url),
        ).fetchone()

        now = _utc_now()
        raw_payload_json = json.dumps(job.raw_payload, sort_keys=True)

        if existing:
            job_id = int(existing["id"])
            self._connection.execute(
                """
                UPDATE jobs
                SET fingerprint = ?, url = ?, canonical_url = ?, title = ?, company = ?, location = ?,
                    posting_date = ?, description = ?, raw_payload_json = ?, last_seen_at = ?
                WHERE id = ?
                """,
                (
                    fingerprint,
                    job.url,
                    canonical_url,
                    job.title,
                    job.company,
                    job.location,
                    job.posting_date,
                    job.description,
                    raw_payload_json,
                    now,
                    job_id,
                ),
            )
            self._connection.commit()
            return job_id, False

        cursor = self._connection.execute(
            """
            INSERT INTO jobs(
                fingerprint, source, source_job_id, url, canonical_url, title, company,
                location, posting_date, description, raw_payload_json, first_seen_at, last_seen_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                fingerprint,
                job.source,
                job.source_job_id,
                job.url,
                canonical_url,
                job.title,
                job.company,
                job.location,
                job.posting_date,
                job.description,
                raw_payload_json,
                now,
                now,
            ),
        )
        self._connection.commit()
        return int(cursor.lastrowid), True

    def get_unprocessed_jobs(
        self,
        cv_version_id: int,
        model_name: str,
        prompt_version: str,
        limit: int,
    ) -> list[CandidateJob]:
        rows = self._connection.execute(
            """
            SELECT j.*
            FROM jobs j
            LEFT JOIN evaluations e
                ON j.id = e.job_id
               AND e.cv_version_id = ?
               AND e.model_name = ?
               AND e.prompt_version = ?
            WHERE e.id IS NULL
            ORDER BY j.last_seen_at DESC
            LIMIT ?
            """,
            (cv_version_id, model_name, prompt_version, limit),
        ).fetchall()

        return [_candidate_from_row(row) for row in rows]

    def get_job_by_id(self, job_id: int) -> CandidateJob | None:
        row = self._connection.execute(
            "SELECT * FROM jobs WHERE id = ? LIMIT 1",
            (job_id,),
        ).fetchone()
        if row is None:
            return None
        return _candidate_from_row(row)

    def evaluation_exists(
        self, job_id: int, cv_version_id: int, model_name: str, prompt_version: str
    ) -> bool:
        row = self._connection.execute(
            """
            SELECT 1
            FROM evaluations
            WHERE job_id = ? AND cv_version_id = ? AND model_name = ? AND prompt_version = ?
            """,
            (job_id, cv_version_id, model_name, prompt_version),
        ).fetchone()
        return row is not None

    def save_evaluation(
        self,
        job_id: int,
        cv_version_id: int,
        model_name: str,
        prompt_version: str,
        evaluation: EvaluationResult,
    ) -> None:
        self._connection.execute(
            """
            INSERT OR IGNORE INTO evaluations(
                job_id, cv_version_id, model_name, prompt_version, score, fit_summary,
                strengths_json, gaps_json, recommendation, reasoning, raw_model_output, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job_id,
                cv_version_id,
                model_name,
                prompt_version,
                evaluation.score,
                evaluation.fit_summary,
                json.dumps(evaluation.strengths),
                json.dumps(evaluation.gaps),
                evaluation.recommendation,
                evaluation.reasoning,
                evaluation.raw_model_output,
                _utc_now(),
            ),
        )
        self._connection.commit()

    def artifact_exists(
        self, job_id: int, cv_version_id: int, generation_version: str
    ) -> bool:
        row = self._connection.execute(
            """
            SELECT 1
            FROM artifacts
            WHERE job_id = ? AND cv_version_id = ? AND generation_version = ?
            """,
            (job_id, cv_version_id, generation_version),
        ).fetchone()
        return row is not None

    def save_artifact(
        self,
        job_id: int,
        cv_version_id: int,
        generation_version: str,
        output_dir: str,
        cv_path: str,
        cover_letter_path: str,
        summary_path: str,
        source_link_path: str,
        job_snapshot_path: str,
    ) -> None:
        self._connection.execute(
            """
            INSERT OR IGNORE INTO artifacts(
                job_id, cv_version_id, generation_version, output_dir,
                cv_path, cover_letter_path, summary_path,
                source_link_path, job_snapshot_path, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job_id,
                cv_version_id,
                generation_version,
                output_dir,
                cv_path,
                cover_letter_path,
                summary_path,
                source_link_path,
                job_snapshot_path,
                _utc_now(),
            ),
        )
        self._connection.commit()

    def list_high_matches(
        self, min_score: int, limit: int = 50
    ) -> list[dict[str, Any]]:
        rows = self._connection.execute(
            """
            SELECT
                j.id AS job_id,
                j.title,
                j.company,
                j.location,
                j.url,
                e.score,
                e.fit_summary,
                e.created_at AS evaluated_at,
                a.cv_path,
                a.cover_letter_path,
                a.summary_path
            FROM evaluations e
            JOIN jobs j ON j.id = e.job_id
            LEFT JOIN artifacts a ON a.job_id = e.job_id AND a.cv_version_id = e.cv_version_id
            WHERE e.score >= ?
            ORDER BY e.score DESC, e.created_at DESC
            LIMIT ?
            """,
            (min_score, limit),
        ).fetchall()
        return [dict(row) for row in rows]

    def status_summary(self) -> dict[str, Any]:
        job_count = self._single_int("SELECT COUNT(*) FROM jobs")
        eval_count = self._single_int("SELECT COUNT(*) FROM evaluations")
        artifact_count = self._single_int("SELECT COUNT(*) FROM artifacts")

        active_cv_row = self._connection.execute(
            "SELECT cv_hash, file_path, created_at FROM cv_versions WHERE is_active = 1 LIMIT 1"
        ).fetchone()
        last_run_row = self._connection.execute(
            "SELECT * FROM runs ORDER BY id DESC LIMIT 1"
        ).fetchone()

        return {
            "jobs": job_count,
            "evaluations": eval_count,
            "artifacts": artifact_count,
            "active_cv": dict(active_cv_row) if active_cv_row else None,
            "last_run": dict(last_run_row) if last_run_row else None,
        }

    def delete_evaluation_and_artifacts(
        self,
        job_id: int,
        cv_version_id: int,
        model_name: str,
        prompt_version: str,
        generation_version: str,
    ) -> dict[str, int]:
        artifact_cursor = self._connection.execute(
            """
            DELETE FROM artifacts
            WHERE job_id = ? AND cv_version_id = ? AND generation_version = ?
            """,
            (job_id, cv_version_id, generation_version),
        )
        evaluation_cursor = self._connection.execute(
            """
            DELETE FROM evaluations
            WHERE job_id = ? AND cv_version_id = ? AND model_name = ? AND prompt_version = ?
            """,
            (job_id, cv_version_id, model_name, prompt_version),
        )
        self._connection.commit()

        return {
            "deleted_evaluations": evaluation_cursor.rowcount,
            "deleted_artifacts": artifact_cursor.rowcount,
        }

    def get_active_cv_version_id(self) -> int | None:
        row = self._connection.execute(
            "SELECT id FROM cv_versions WHERE is_active = 1 LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        return int(row["id"])

    def _single_int(self, sql: str) -> int:
        row = self._connection.execute(sql).fetchone()
        if row is None:
            return 0
        return int(row[0])


def _candidate_from_row(row: sqlite3.Row) -> CandidateJob:
    return CandidateJob(
        job_id=int(row["id"]),
        source=row["source"],
        source_job_id=row["source_job_id"],
        url=row["url"],
        canonical_url=row["canonical_url"],
        title=row["title"],
        company=row["company"],
        location=row["location"],
        posting_date=row["posting_date"],
        description=row["description"],
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()
