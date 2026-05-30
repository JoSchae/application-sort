from __future__ import annotations

from pathlib import Path
import re

from jobmatcher.models import CVDocument
from jobmatcher.utils.hash import sha256_text

_SECTION_PATTERN = re.compile(r"^##\s+(?P<title>.+?)\s*$", re.MULTILINE)


def load_cv_document(cv_path: str) -> CVDocument:
    path = Path(cv_path)
    if not path.exists():
        raise FileNotFoundError(f"Base CV file not found: {cv_path}")

    content = path.read_text(encoding="utf-8")
    sections = _parse_sections(content)

    return CVDocument(
        file_path=str(path.resolve()),
        content_markdown=content,
        cv_hash=sha256_text(content),
        sections=sections,
    )


def _parse_sections(markdown: str) -> dict[str, str]:
    matches = list(_SECTION_PATTERN.finditer(markdown))
    if not matches:
        return {"full_document": markdown.strip()}

    sections: dict[str, str] = {}
    for index, match in enumerate(matches):
        section_title = match.group("title").strip().lower()
        body_start = match.end()
        body_end = (
            matches[index + 1].start() if index + 1 < len(matches) else len(markdown)
        )
        section_body = markdown[body_start:body_end].strip()
        sections[section_title] = section_body

    if "full_document" not in sections:
        sections["full_document"] = markdown.strip()
    return sections
