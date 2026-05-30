# Job Matcher Service

Python background batch service that:

- Searches jobs from configurable sources using a query you control.
- Scores each job against your base CV using AI.
- Generates a tailored CV and cover letter when score >= threshold (default 8/10).
- Stores processed jobs and artifacts idempotently so restart does not duplicate work.

See `INSTRUCTIONS.md` for full setup and usage.
