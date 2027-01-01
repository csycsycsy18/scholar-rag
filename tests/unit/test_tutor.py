from uuid import uuid4

import pytest

from scholar_rag import tutor
from scholar_rag.config import Settings, UserError
from scholar_rag.database import connect
from scholar_rag.demo import setup
from scholar_rag.integrations.notion import digest_note, draft
from scholar_rag.learning.analysis import schedule


def test_schedule(tmp_path):
    s = Settings(tmp_path)
    setup(s)
    with connect(s) as db:
        r = tutor.prepare(db, "english", "阅读", count=1)
        assert not r["recorded"]
        assert r["preview"] and r["examples"]
        key = r["preview"][0]
        assert r["examples"][0]["qid"] != key
        assert r["examples"][0]["material_id"] != db.scalar(
            "SELECT material_id FROM questions WHERE qid=?", (key,)
        )
        assert db.scalar("SELECT count(*) FROM quizzes") == 0
    with connect(s, write=True) as db:
        uid = str(uuid4())
        r = tutor.event(db, "english", "阅读", uid, "learned")
        assert not r["replay"]
        assert tutor.event(db, "english", "阅读", uid, "learned")["replay"]
        assert len(schedule(db, "english")) == 1
        with pytest.raises(UserError):
            tutor.event(db, "english", "阅读", uid, "reviewed")


def test_notes(monkeypatch):
    body = "Example paragraph"
    meta = dict(
        page="demo-only",
        truncated=False,
        unknown=0,
        edited="v1",
        latest_edited="v1",
        body=body,
        original_hash=digest_note(body),
        old=body,
        new=body + " extended",
    )
    monkeypatch.delenv("SCHOLAR_NOTION_CS", raising=False)
    with pytest.raises(UserError):
        draft("cs", meta, True)
    monkeypatch.setenv("SCHOLAR_NOTION_CS", "demo-only")
    assert draft("cs", meta, True)["published"] is False
    for bad in [
        dict(page="wrong"),
        dict(latest_edited="v2"),
        dict(old="missing"),
        dict(unknown=2),
        dict(truncated=True),
    ]:
        with pytest.raises(UserError):
            draft("cs", meta | bad, True)
    with pytest.raises(UserError):
        draft("cs", meta, False)
