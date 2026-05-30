from jobmatcher.models import JobPosting
from jobmatcher.utils.hash import canonicalize_url, job_fingerprint


def test_canonicalize_url_removes_tracking_params() -> None:
    raw = "https://www.linkedin.com/jobs/view/12345/?utm_source=x&trk=y&foo=bar"
    cleaned = canonicalize_url(raw)
    assert "utm_source" not in cleaned
    assert "trk=" not in cleaned
    assert "foo=bar" in cleaned


def test_job_fingerprint_ignores_source_identity() -> None:
    common = {
        "title": "Backend Engineer",
        "company": "Example GmbH",
        "location": "Berlin",
        "description": "Build APIs and distributed systems.",
        "url": "https://www.linkedin.com/jobs/view/12345/",
        "posting_date": "2026-05-29",
    }

    job_a = JobPosting(source="adzuna", source_job_id="a-1", **common)
    job_b = JobPosting(source="jsearch", source_job_id="b-2", **common)

    assert job_fingerprint(job_a) == job_fingerprint(job_b)
