"""Prepare a small optimistic patch for a host connector. This module cannot publish it."""

from __future__ import annotations

import os
import re

from ..common import fingerprint, text
from ..config import require
from ..subjects import subject


def draft(course, snapshot, completed):
    variable = "SCHOLAR_NOTION_" + subject(course).upper()
    expected = os.environ.get(variable)
    require(expected, "No private note target configured. Keep a local draft.")
    require(completed, "A completed lesson is required")
    require(isinstance(snapshot, dict), "Expected a note snapshot")
    require(snapshot.get("page") == expected, "Page mismatch")
    require(
        snapshot.get("truncated") is False and snapshot.get("unknown") == 0, "Incomplete snapshot"
    )
    require(
        snapshot.get("edited") and snapshot.get("edited") == snapshot.get("latest_edited"),
        "Page changed",
    )
    old, new, body = [snapshot.get(k) for k in ("old", "new", "body")]
    for value, limit in ((old, 12000), (new, 18000), (body, 120000)):
        text(value, limit)
    require(snapshot.get("original_hash") == fingerprint(body), "Page text changed")
    require(
        not re.search(r"<(?:page|database|unknown|synced_block|data-source)\b", old + new, re.I),
        "Only edit plain sections",
    )
    if new in body:
        return {"state": "unchanged", "published": False}
    require(body.count(old) == 1, "Expected a unique section anchor")
    return {
        "state": "draft",
        "published": False,
        "old": old,
        "new": new,
        "version": snapshot["edited"],
    }


def digest_note(body):
    text(body, 120000)
    return fingerprint(body)
