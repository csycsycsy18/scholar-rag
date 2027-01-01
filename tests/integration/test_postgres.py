"""Use scripts/check_postgres.py --run-container, never an existing learning database."""

import os
import uuid

import pytest

from scholar_rag.config import Settings
from scholar_rag.database import connect
from scholar_rag.demo import setup
from scholar_rag.embedding.index import build, scores
from scholar_rag.ingestion import documents as docs
from scholar_rag.learning import quiz
from scholar_rag.retrieval.hybrid import search

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(
        not os.getenv("SCHOLAR_TEST_INSTANCE"), reason="disposable container required"
    ),
]


class Stub:
    def encode(self, items):
        return [[1.0, 1.0 + len(x) % 7, 3.0] for x in items]


@pytest.fixture(scope="module")
def pg(tmp_path_factory):
    s = Settings(tmp_path_factory.mktemp("pg"), profile="test", dimensions=3, model="integration")
    assert setup(s)["questions"] == 48
    assert setup(s)["added"] == 0
    return s


def test_rollback_and_lock(pg):
    uid = str(uuid.uuid4())
    with connect(pg, write=True, rollback=True) as writer:
        assert writer.scalar("SELECT current_database()") == "scholar_rag_test"
        quiz.plan(writer, "cs", uid, start=True, ids=["cs-2024-005"])
        quiz.record(writer, "cs", uid, "submit", [{"slot": 1, "answer": "C"}])
        assert quiz.review(writer, "cs", uid)["graded"] == 1
        with connect(pg) as reader:
            assert reader.scalar("SELECT count(*) FROM quizzes") == 0
            assert not reader.scalar("SELECT pg_try_advisory_xact_lock(7140219)")
    with connect(pg) as db:
        assert db.scalar("SELECT count(*) FROM quizzes") == 0
        assert db.scalar("SELECT count(*) FROM attempts") == 0


def test_scores_and_routes(pg):
    stub = Stub()
    assert build(pg, stub, apply=True)["to_encode"] > 0
    assert build(pg, stub, apply=True)["to_encode"] == 0
    s = Settings(pg.home, dimensions=3, model="integration")
    setup(s)
    build(s, stub, apply=True)
    with connect(pg) as real, connect(s) as local:
        sql = scores(real, pg, "question", {"stem"}, query_vector=[1.0, 2.0, 3.0])
        ref = scores(local, s, "question", {"stem"}, query_vector=[1.0, 2.0, 3.0])
        assert len(sql) == len(ref) == 48
        assert max(abs(v["stem"] - ref[k]["stem"]) for k, v in sql.items()) < 1e-6
        result = search(real, pg, "cs", "滑动窗口", provider=stub)
        assert result["route"] == "hybrid" and result["items"]


def test_version_drift(pg):
    with connect(pg, write=True, rollback=True) as db:
        original = docs.head(db, "demo/math")
        replacement = docs.parse(b"# Test\nnew", "guide.md", "math", "demo/math")
        docs.apply(db, [replacement], docs.preview(db, [replacement])["token"])
        assert not docs.outline(db, "math", "高等数学/极限")
        docs.activate(db, "demo/math", 1, 2)
        assert docs.outline(db, "math", "高等数学/极限")
    with connect(pg) as db:
        assert docs.head(db, "demo/math") == original
