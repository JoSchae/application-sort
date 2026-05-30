from __future__ import annotations

import argparse
import json
from typing import Sequence

from jobmatcher.config import AppConfig, ConfigError, load_config
from jobmatcher.cv.loader import load_cv_document
from jobmatcher.db.repository import Repository
from jobmatcher.logging_utils import configure_logging
from jobmatcher.pipeline.run_batch import run_batch


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        config = load_config(args.config)
    except ConfigError as exc:
        print(f"Config error: {exc}")
        return 2

    configure_logging(config.service.log_file, verbose=getattr(args, "verbose", False))

    if args.command == "run":
        return _handle_run(config, args)
    if args.command == "status":
        return _handle_status(config)
    if args.command == "list-high-matches":
        return _handle_list_high_matches(config, args)
    if args.command == "reprocess":
        return _handle_reprocess(config, args)

    parser.print_help()
    return 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Local AI-assisted job matcher")
    parser.add_argument(
        "--config",
        default="config/config.yaml",
        help="Path to config YAML (default: config/config.yaml)",
    )

    subparsers = parser.add_subparsers(dest="command")

    run_parser = subparsers.add_parser("run", help="Run one processing batch")
    run_parser.add_argument(
        "--job-id", type=int, default=None, help="Process only this job ID"
    )
    run_parser.add_argument(
        "--max-jobs",
        type=int,
        default=None,
        help="Override runtime.max_jobs_per_run for this run",
    )
    run_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Evaluate jobs but skip writing generated artifacts",
    )
    run_parser.add_argument(
        "--skip-ingest",
        action="store_true",
        help="Skip source ingestion and process existing queued jobs only",
    )
    run_parser.add_argument(
        "--verbose", action="store_true", help="Enable verbose logging"
    )

    status_parser = subparsers.add_parser("status", help="Show DB and run status")
    status_parser.add_argument(
        "--verbose", action="store_true", help="Enable verbose logging"
    )

    list_parser = subparsers.add_parser(
        "list-high-matches",
        help="List high-score matches and generated artifact paths",
    )
    list_parser.add_argument("--min-score", type=int, default=8)
    list_parser.add_argument("--limit", type=int, default=50)
    list_parser.add_argument(
        "--verbose", action="store_true", help="Enable verbose logging"
    )

    reprocess_parser = subparsers.add_parser(
        "reprocess",
        help="Delete evaluation/artifacts for one job and optionally rerun it",
    )
    reprocess_parser.add_argument("--job-id", type=int, required=True)
    reprocess_parser.add_argument(
        "--run-now",
        action="store_true",
        help="Immediately run this single job after deletion",
    )
    reprocess_parser.add_argument(
        "--with-ingest",
        action="store_true",
        help="If --run-now, re-ingest sources before rerunning",
    )
    reprocess_parser.add_argument(
        "--verbose", action="store_true", help="Enable verbose logging"
    )

    return parser


def _handle_run(config: AppConfig, args: argparse.Namespace) -> int:
    if args.max_jobs is not None:
        config.runtime.max_jobs_per_run = max(1, int(args.max_jobs))

    result = run_batch(
        config=config,
        forced_job_id=args.job_id,
        dry_run_override=True if args.dry_run else None,
        ingest_before_process=not args.skip_ingest,
    )

    print(
        json.dumps(
            {
                "run_id": result.run_id,
                "status": result.status,
                "stats": result.stats.as_dict(),
                "database": config.service.database_path,
                "output_dir": config.service.output_dir,
            },
            indent=2,
            sort_keys=True,
        )
    )

    return 0 if result.status == "success" else 1


def _handle_status(config: AppConfig) -> int:
    repository = Repository(config.service.database_path)
    repository.init_schema()
    try:
        summary = repository.status_summary()
    finally:
        repository.close()

    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


def _handle_list_high_matches(config: AppConfig, args: argparse.Namespace) -> int:
    repository = Repository(config.service.database_path)
    repository.init_schema()
    try:
        rows = repository.list_high_matches(min_score=args.min_score, limit=args.limit)
    finally:
        repository.close()

    print(json.dumps(rows, indent=2, sort_keys=True))
    return 0


def _handle_reprocess(config: AppConfig, args: argparse.Namespace) -> int:
    repository = Repository(config.service.database_path)
    repository.init_schema()
    try:
        cv = load_cv_document(config.cv.base_cv_path)
        cv_version_id = repository.upsert_cv_version(cv)
        deleted = repository.delete_evaluation_and_artifacts(
            job_id=args.job_id,
            cv_version_id=cv_version_id,
            model_name=config.ai.model,
            prompt_version=config.ai.prompt_version,
            generation_version=config.ai.generation_version,
        )
    finally:
        repository.close()

    output = {
        "job_id": args.job_id,
        "deleted": deleted,
    }

    if args.run_now:
        result = run_batch(
            config=config,
            forced_job_id=args.job_id,
            ingest_before_process=args.with_ingest,
        )
        output["rerun"] = {
            "run_id": result.run_id,
            "status": result.status,
            "stats": result.stats.as_dict(),
        }

    print(json.dumps(output, indent=2, sort_keys=True))
    return 0
