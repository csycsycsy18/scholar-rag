"""Shared value objects and stable identities; no global mutable configuration."""

import hashlib
import json
import math
from datetime import UTC, datetime
from pathlib import Path

from .config import require


def dump(value) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    )


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fingerprint(data) -> str:
    return sha(dump(data).encode("utf-8"))


def text(value, limit=500):
    require(
        isinstance(value, str) and 0 < len(value.strip()) <= limit and "\0" not in value,
        "Missing or invalid text",
    )
    return value.strip()


def number(value, maximum=100):
    require(
        type(value) in (float, int) and 0 <= value <= maximum and math.isfinite(value),
        "Out-of-range number",
    )
    return value


def instant():
    return datetime.now(UTC).isoformat(timespec="microseconds")


def plain_file(path: Path, limit: int) -> bytes:
    require(
        path.is_file() and not path.is_symlink() and path.stat().st_size <= limit,
        "Expected a regular file within the size limit",
    )
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit, "File changed while reading")
    return data
