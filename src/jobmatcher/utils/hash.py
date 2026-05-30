from __future__ import annotations

from hashlib import sha256
import json
from urllib.parse import parse_qsl, urlparse, urlencode, urlunparse

from jobmatcher.models import JobPosting


_TRACKING_QUERY_KEYS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "trk",
    "trkEmail",
    "trackingId",
}


def sha256_text(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


def sha256_json(value: dict) -> str:
    serialized = json.dumps(value, ensure_ascii=True, sort_keys=True)
    return sha256_text(serialized)


def canonicalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    query_items = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k not in _TRACKING_QUERY_KEYS
    ]
    clean_query = urlencode(sorted(query_items))

    normalized = parsed._replace(query=clean_query, fragment="")
    return urlunparse(normalized)


def job_fingerprint(job: JobPosting) -> str:
    fingerprint_payload = {
        "title": _normalize_whitespace(job.title),
        "company": _normalize_whitespace(job.company),
        "location": _normalize_whitespace(job.location),
        "posting_date": job.posting_date or "",
        "canonical_url": canonicalize_url(job.url),
        "description_head": _normalize_whitespace(job.description)[:300],
    }
    return sha256_json(fingerprint_payload)


def _normalize_whitespace(value: str) -> str:
    return " ".join(value.split())
