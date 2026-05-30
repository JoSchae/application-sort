# Job Matcher Instructions

This project is a Python batch service that you start and stop manually.

It will:

1. Search for jobs using your configurable query.
2. Filter/save LinkedIn job links (when `search.linkedin_only: true`).
3. Use AI to analyze fit between each job and your base CV.
4. Score each job from 1 to 10.
5. For score >= `search.min_score_for_generation` (default 8), generate:
   - tailored CV in Markdown
   - tailored cover letter in Markdown
   - summary in Markdown
6. Persist everything in SQLite so restarts do not regenerate duplicates for the same job + CV hash + generation version.

## 1. What You Need To Configure

### Base CV

Edit [config/base_cv.md](config/base_cv.md) with your real CV content.

### Job Query

Edit [config/config.yaml](config/config.yaml):

- `search.query`
- `search.location`
- `search.linkedin_only` (keep true to only keep LinkedIn URLs)
- `search.min_score_for_generation` (default 8)

### Job Sources (legal-first)

By default, source order is:

1. `adzuna`
2. `jsearch`
3. `linkedin_guest` (disabled fallback)

Configure source credentials in your environment or directly in config.

Recommended: put credentials in your shell environment before running:

- `ADZUNA_APP_ID`
- `ADZUNA_APP_KEY`
- `RAPIDAPI_KEY` (only if using jsearch)

You can also enable/disable each source in [config/config.yaml](config/config.yaml).

### Ollama Connection

Edit [config/config.yaml](config/config.yaml) under `ai`:

- `ai.base_url` (example: `http://127.0.0.1:11434`)
- `ai.model` (example: `qwen2.5:7b-instruct-q4_K_M`)
- `ai.max_scoring_tokens`
- `ai.max_generation_tokens`

For your 8GB VRAM setup, start with a quantized 7B instruct model.

## 2. Install

From project root:

```bash
python -m pip install -e .
```

Optional test dependencies:

```bash
python -m pip install -e .[dev]
```

## 3. Run Commands

### Run one batch

```bash
jobmatcher run --config config/config.yaml
```

### Dry run (score only, no file generation)

```bash
jobmatcher run --config config/config.yaml --dry-run
```

### Process one known job id only

```bash
jobmatcher run --config config/config.yaml --job-id 123 --skip-ingest
```

### Show status

```bash
jobmatcher status --config config/config.yaml
```

### List high-score matches

```bash
jobmatcher list-high-matches --config config/config.yaml --min-score 8 --limit 50
```

### Reprocess one job (delete prior evaluation/artifacts, then rerun)

```bash
jobmatcher reprocess --config config/config.yaml --job-id 123 --run-now
```

## 4. Output Locations

- Database: [data/jobs.db](data/jobs.db)
- Logs: [logs/service.log](logs/service.log)
- Generated artifacts: [outputs/job_matches](outputs/job_matches)

Each generated job folder includes:

- `cv_tailored.md`
- `cover_letter.md`
- `summary.md`
- `source_link.txt`
- `job_offer.md`

## 5. Idempotency Rules

Duplicates are prevented by:

1. Job fingerprinting over canonical URL + normalized posting fields.
2. One evaluation per `(job_id, cv_version_id, model_name, prompt_version)`.
3. One artifact set per `(job_id, cv_version_id, generation_version)`.

This means restart-safe behavior by default.

## 6. Important Notes

1. AI fit analysis is already fully AI-driven (`JobScorer`), including the 1-10 score.
2. Generation is also AI-driven (`ArtifactGenerator`) and only happens for score >= threshold.
3. `linkedin_guest` source is optional fallback and disabled by default; enabling it may increase compliance risk depending on usage.

## 7. Quick First Run Checklist

1. Fill [config/base_cv.md](config/base_cv.md) with your CV.
2. Set `search.query` and `search.location` in [config/config.yaml](config/config.yaml).
3. Set source credentials (Adzuna/RapidAPI) and enable at least one source.
4. Set your Ollama URL/model in [config/config.yaml](config/config.yaml).
5. Execute `jobmatcher run --config config/config.yaml`.
6. Check generated folders under [outputs/job_matches](outputs/job_matches).
