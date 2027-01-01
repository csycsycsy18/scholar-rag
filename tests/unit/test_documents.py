import pytest

from scholar_rag.config import Settings, UserError
from scholar_rag.database import connect
from scholar_rag.ingestion import documents as d


def doc(value, key="algebra"):
    return d.parse(
        ("# Basis\n" + value + "\n# Appendix\nForecast").encode(), "guide.md", "math", key
    )


def put(db, s):
    return d.apply(db, [s], d.preview(db, [s])["token"])


def test_revisions(tmp_path):
    with connect(Settings(tmp_path), initialize=True) as db:
        a, b = doc("a"), doc("b")
        assert put(db, a)["states"] == ["new"]
        assert put(db, a)["states"] == ["unchanged"]
        assert len(d.sections(db)) == len(d.sections(db, appendix=True)) == 1
        assert put(db, doc("a", "copy"))["states"] == ["alias"]
        assert db.scalar("SELECT count(*) FROM sources") == 1
        db.execute("INSERT INTO topics VALUES(?,?)", ("math", "basis"))
        d.bind(db, "math", "basis", "algebra", a.digest, 1)
        with pytest.raises(UserError):
            d.bind(db, "math", "basis", "algebra", a.digest, 2)
        assert d.outline(db, "math", "basis/child")[0]["direct"] is False
        stale = d.preview(db, [b])
        put(db, b)
        assert put(db, a)["states"] == ["historical"]
        assert d.diff(db, "algebra", 1, 2)
        assert d.outline(db, "math", "basis") == []
        assert d.activate(db, "algebra", 1, 2)["generation"] == 3
        assert d.outline(db, "math", "basis")[0]["direct"] is True
        with pytest.raises(UserError):
            d.apply(db, [b], stale["token"])
        with pytest.raises(UserError):
            d.activate(db, "algebra", 2, 1)
        assert len(d.history(db, "algebra")["events"]) == 3


def test_batch(tmp_path):
    folder = tmp_path / "inputs"
    folder.mkdir()
    for n in ("a.md", "b.md"):
        (folder / n).write_text("abc", encoding="utf8")
    batch = d.collect(folder, "数学二")
    with connect(Settings(tmp_path), initialize=True) as db:
        token = d.preview(db, batch)["token"]
        assert d.apply(db, batch, token)["states"] == ["new", "alias"]
        assert db.scalar("SELECT count(*) FROM chunks") == 1
        with pytest.raises(UserError):
            d.preview(db, [*batch, *batch])
        assert "".join(r["body"] for r in d.sections(db, key="b.md")) == "abc"
    with pytest.raises(UserError):
        d.parse(b"", "blank.pdf", "cs")
