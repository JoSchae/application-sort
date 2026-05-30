from __future__ import annotations

import json


class JsonParseError(ValueError):
    pass


def parse_json_object(text: str) -> dict:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = _strip_fenced_block(stripped)

    try:
        data = json.loads(stripped)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass

    start = stripped.find("{")
    end = stripped.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise JsonParseError("No JSON object found in model output")

    snippet = stripped[start : end + 1]
    try:
        data = json.loads(snippet)
    except json.JSONDecodeError as exc:
        raise JsonParseError(f"Could not parse JSON payload: {exc}") from exc

    if not isinstance(data, dict):
        raise JsonParseError("Model output was valid JSON but not an object")
    return data


def _strip_fenced_block(text: str) -> str:
    lines = text.splitlines()
    if len(lines) >= 3 and lines[0].startswith("```") and lines[-1].startswith("```"):
        return "\n".join(lines[1:-1]).strip()
    return text
