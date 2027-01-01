import pytest

from scholar_rag.config import Settings, UserError
from scholar_rag.database import connect
from scholar_rag.embedding.index import build
from scholar_rag.ingestion.questions import plan, publish
from scholar_rag.retrieval.hybrid import _neural, fuse, search
from scholar_rag.retrieval.lexical import expand, terms


def test_words():
    assert (terms("回退 N 帧") & terms("GBN")).total() > 0
    assert (terms("回退Ｎ帧") & terms("GBN")).total() > 0
    assert not (terms("abc gb n") & terms("GBN"))
    assert (terms("快表") & terms("TLB")).total() > 0
    assert "换序" in expand("math", "交换积分的顺序")
    assert terms("滑动 窗口")["动窗"] == 1


def test_ties():
    signals = {"b": {"x": 1}, "c": {"x": 0.9}, "a": {"x": 1}}
    order, t = fuse(signals, {"x": 2}, 10, 1)
    assert order == ["a", "b"] and t["a"] == t["b"]


def test_graphics_preserve_position():
    items = {
        i: dict(
            subject="cs",
            kind="single",
            topics=["Graph"],
            stem="图示",
            choices={"A": "图", "B": "图"},
            regions=[{"role": "question"}] if i == 0 else [],
        )
        for i in range(3)
    }
    assert _neural(
        "示意图", items, [0, 1, 2], {k: {} for k in items}, "cs", lambda *_: [0, 1, 4]
    ) == [0, 2, 1]


class Stub:
    def encode(self, texts):
        return [[1, 2] if "coffee" in t else [1, 0] for t in texts]


def test_hybrid(tmp_path):
    settings = Settings(tmp_path, model="stub", dimensions=2)
    rows = [
        dict(
            subject="english",
            year=2024,
            number=i,
            kind="manual",
            stem=stem,
            topics=["Reading"],
            source="test fixture",
            material="coffee",
            material_id=group,
        )
        for i, (stem, group) in enumerate(
            [("coffee", "x"), ("Coffee filter", "x"), ("Tea", "y")], 1
        )
    ]
    with connect(settings, initialize=True) as db:
        publish(db, rows, plan(db, rows)[1]["token"])
        assert search(db, settings, "english", "coffee")["route"] == "bm25"
    build(settings, Stub(), apply=True)
    with connect(settings) as db:

        def fake(query, docs):
            assert "coffee" in docs[0].lower()
            return list(range(len(docs)))

        r = search(
            db,
            settings,
            "english",
            "coffee",
            provider=Stub(),
            scorer=fake,
            explain=True,
            distinct=True,
        )
        assert len(r["items"]) == 2 and r["reranker"] == "bge"
        assert isinstance(r["items"][0]["material"], str)
        assert isinstance(r["items"][0]["scores"]["material"], float)
        assert (
            search(db, settings, "english", related="english-2024-001")["items"][0]["number"] == 3
        )
        with pytest.raises(UserError):
            search(db, settings, "english", "coffee", mode="solution")

        def broken(*args):
            raise RuntimeError()

        fallback = search(db, settings, "english", "coffee", provider=Stub(), scorer=broken)
        assert fallback["reranker"] == "unavailable"
        with pytest.raises(UserError):
            search(
                db,
                Settings(tmp_path, model="stub", dimensions=2, strict=True),
                "english",
                "coffee",
                provider=Stub(),
                scorer=broken,
            )
