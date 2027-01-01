import pytest

from scholar_rag.config import Settings, UserError
from scholar_rag.database import connect
from scholar_rag.embedding.index import build, scores
from scholar_rag.embedding.ollama import normalized
from scholar_rag.ingestion import documents as d


class Stub:
    def encode(self, items):
        return [[1.0, len(x)] for x in items]


def test_reuse(tmp_path):
    settings = Settings(tmp_path, dimensions=2, model="test-only")

    def ingest(value):
        s = d.parse(("# Overview\nIntro\n# Method\n" + value).encode(), "notes.md", "math")
        with connect(settings, initialize=True) as db:
            d.apply(db, [s], d.preview(db, [s])["token"])

    ingest("x")
    assert build(settings, Stub(), apply=True)["to_encode"] == 2
    assert build(settings, Stub(), apply=True)["to_encode"] == 0
    ingest("new text")
    assert build(settings, Stub(), apply=True)["to_encode"] == 1
    with connect(settings) as db:
        assert db.scalar("SELECT count(*) FROM vectors") == 3
        assert db.scalar("SELECT count(*) FROM representations") == 4
        assert len(scores(db, settings, "chunk", {"body"}, query_vector=[1, 2])) == 4


def test_dimensions():
    for v in ([1], [0, 0], [float("inf"), 2], [True, 3]):
        with pytest.raises(UserError):
            normalized(v, 2)
