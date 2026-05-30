from pathlib import Path

from jobmatcher.config import load_config


def test_config_paths_resolve_from_project_root_when_under_config_dir(
    tmp_path: Path,
) -> None:
    project_root = tmp_path
    config_dir = project_root / "config"
    config_dir.mkdir(parents=True)

    config_file = config_dir / "config.yaml"
    config_file.write_text(
        """
service:
  data_dir: "./data"
  database_path: "./data/jobs.db"
  output_dir: "./outputs/job_matches"
  log_file: "./logs/service.log"
cv:
  base_cv_path: "./config/base_cv.md"
search:
  query: "python"
runtime:
  max_jobs_per_run: 1
  stop_after_minutes: 1
""".strip(),
        encoding="utf-8",
    )

    config = load_config(str(config_file))

    assert Path(config.service.data_dir) == project_root / "data"
    assert Path(config.service.database_path) == project_root / "data" / "jobs.db"
    assert Path(config.service.output_dir) == project_root / "outputs" / "job_matches"
    assert Path(config.service.log_file) == project_root / "logs" / "service.log"
    assert Path(config.cv.base_cv_path) == project_root / "config" / "base_cv.md"
