"""A small original dataset. Only initialize an empty or identical demo namespace."""

from __future__ import annotations

import json
from pathlib import Path

from .config import require
from .database import connect
from .ingestion import documents, questions
from .subjects import SUBJECTS

RESOURCES = Path(__file__).parent / "resources"


def samples():
    rows = [
        json.loads(line)
        for line in (RESOURCES / "questions.jsonl").read_text(encoding="utf8").splitlines()
    ]
    guides = [
        documents.parse((RESOURCES / (s + ".md")).read_bytes(), s + ".md", s, "demo/" + s)
        for s in SUBJECTS
    ]
    return rows, guides


def setup(settings):
    rows, guides = samples()
    with connect(settings, initialize=True) as db:
        candidates, report = questions.plan(db, rows)
        existing = set(questions.fetch(db))
        require(
            existing <= {q["qid"] for q, _, _ in candidates},
            "Use an empty, separate store for the demo",
        )
        require(
            {r["doc_key"] for r in db.all("SELECT doc_key FROM heads")} <= {s.key for s in guides},
            "This profile already has non-demo documents",
        )
        preview = documents.preview(db, guides)
        require(
            all(d["state"] in ("new", "unchanged") for d in preview["documents"]),
            "Demo documents have changed",
        )
        questions.publish(db, rows, report["token"])
        documents.apply(db, guides, preview["token"])
        for guide in guides:
            for seq, (section, _, _, _, title, _) in enumerate(guide.chunks, 1):
                if section == "body":
                    documents.bind(db, guide.subject, title, guide.key, guide.digest, seq)
        return dict(
            dataset="synthetic-v1",
            questions=db.scalar("SELECT count(*) FROM questions"),
            added=report["new"],
            documents=len(guides),
            links=db.scalar("SELECT count(*) FROM outline_links"),
        )
