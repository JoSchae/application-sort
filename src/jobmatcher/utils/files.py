from __future__ import annotations

from pathlib import Path
import re


_SAFE_FILENAME_PATTERN = re.compile(r"[^a-zA-Z0-9._-]+")


def ensure_directory(path: str) -> Path:
    output = Path(path)
    output.mkdir(parents=True, exist_ok=True)
    return output


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def safe_filename(value: str, max_length: int = 80) -> str:
    compact = _SAFE_FILENAME_PATTERN.sub("-", value.strip()).strip("-")
    if not compact:
        compact = "item"
    return compact[:max_length]
