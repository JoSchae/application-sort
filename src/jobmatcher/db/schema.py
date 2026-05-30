from __future__ import annotations

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint TEXT NOT NULL UNIQUE,
    source TEXT NOT NULL,
    source_job_id TEXT NOT NULL,
    url TEXT NOT NULL,
    canonical_url TEXT NOT NULL,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    location TEXT NOT NULL,
    posting_date TEXT,
    description TEXT NOT NULL,
    raw_payload_json TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_source_external
ON jobs(source, source_job_id);

CREATE INDEX IF NOT EXISTS idx_jobs_last_seen
ON jobs(last_seen_at DESC);

CREATE TABLE IF NOT EXISTS cv_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cv_hash TEXT NOT NULL UNIQUE,
    file_path TEXT NOT NULL,
    content_markdown TEXT NOT NULL,
    sections_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 0 CHECK (is_active IN (0, 1))
);

CREATE INDEX IF NOT EXISTS idx_cv_versions_active
ON cv_versions(is_active);

CREATE TABLE IF NOT EXISTS evaluations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL,
    cv_version_id INTEGER NOT NULL,
    model_name TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    score INTEGER NOT NULL CHECK (score >= 1 AND score <= 10),
    fit_summary TEXT NOT NULL,
    strengths_json TEXT NOT NULL,
    gaps_json TEXT NOT NULL,
    recommendation TEXT NOT NULL,
    reasoning TEXT NOT NULL,
    raw_model_output TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE,
    FOREIGN KEY (cv_version_id) REFERENCES cv_versions(id) ON DELETE CASCADE,
    UNIQUE (job_id, cv_version_id, model_name, prompt_version)
);

CREATE INDEX IF NOT EXISTS idx_evaluations_score
ON evaluations(score DESC);

CREATE TABLE IF NOT EXISTS artifacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL,
    cv_version_id INTEGER NOT NULL,
    generation_version TEXT NOT NULL,
    output_dir TEXT NOT NULL,
    cv_path TEXT NOT NULL,
    cover_letter_path TEXT NOT NULL,
    summary_path TEXT NOT NULL,
    source_link_path TEXT NOT NULL,
    job_snapshot_path TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE,
    FOREIGN KEY (cv_version_id) REFERENCES cv_versions(id) ON DELETE CASCADE,
    UNIQUE (job_id, cv_version_id, generation_version)
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    query_text TEXT NOT NULL,
    location_text TEXT NOT NULL,
    stats_json TEXT,
    error_message TEXT
);

CREATE INDEX IF NOT EXISTS idx_runs_started
ON runs(started_at DESC);
"""
