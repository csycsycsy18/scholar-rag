import pytest

from scholar_rag.config import Settings, UserError
from scholar_rag.database import connect
from scholar_rag.ingestion.questions import fetch, normalize, normalize_answer, plan, publish, view
from scholar_rag.ingestion.splitter import split_numbered

ROW = dict(
    subject="english",
    year=2024,
    number=1,
    kind="single",
    stem="What is the purpose?",
    choices={"A": "Inform", "B": "Compare"},
    answer="a",
    topics=["Reading/Intent"],
    method="Locate the claim",
    possible=0.5,
    material_id="unit",
    material="Read this.",
    source="test fixture",
)


def test_shared(tmp_path):
    with connect(Settings(tmp_path), initialize=True) as db:
        qs = [ROW, dict(ROW, number=2), dict(ROW, subject="cs")]
        receipt = plan(db, qs)[1]
        publish(db, qs, receipt["token"])
        assert plan(db, qs)[1]["new"] == 0
        assert db.scalar("SELECT count(*) FROM materials") == 2
        question = fetch(db, "英语二")["english-2024-001"]
        assert view(question)["material"] == "Read this."
        assert not set(view(question)) & {"answer", "topics", "method", "solution"}
        assert view(question, solution=True)["answer"] == "A"
        with pytest.raises(UserError):
            plan(db, [dict(ROW, stem="different")])
        with pytest.raises(UserError):
            plan(db, [dict(ROW, number=3, material="changed")])
        with pytest.raises(UserError):
            publish(db, qs, receipt["token"])


def test_choice():
    multi = normalize(dict(ROW, kind="multiple", answer="BA"))
    assert normalize_answer(multi, "Ｂ，Ａ") == "AB"
    for invalid in ("AAB", "AA", "Z", "A1"):
        with pytest.raises(UserError):
            normalize_answer(multi, invalid)
    with pytest.raises(UserError):
        normalize(dict(ROW, possible=float("nan")))
    with pytest.raises(UserError):
        normalize(dict(ROW, topics=["a", "a"]))


def test_layout():
    items = split_numbered(["Preface\n1. alpha\nmargin 1.0\n", "next\n2. beta"], 2)
    assert items[0]["pages"] == [1, 2]
    with pytest.raises(UserError):
        split_numbered(["2. Only second"], 2)
