from datetime import date, timedelta

import pytest

from scholar_rag.config import Settings, UserError
from scholar_rag.database import connect
from scholar_rag.ingestion.questions import plan, publish
from scholar_rag.learning import quiz
from scholar_rag.learning.analysis import inventory, mastery, mistakes, track


def fixture():
    q = dict(
        subject="politics",
        year=2023,
        number=1,
        kind="multiple",
        choices={"A": "a", "B": "b", "C": "c"},
        topics=["Method/Scope", "Method/Logic"],
        stem="Pick two.",
        possible=2,
        answer="AC",
        source="test",
    )
    return [
        q,
        dict(q, number=2),
        dict(
            subject="politics",
            year=2023,
            number=3,
            kind="manual",
            topics=["Method/Logic"],
            stem="Explain.",
            source="test",
            possible=6,
        ),
    ]


def seed(s):
    with connect(s, initialize=True) as db:
        cases = fixture()
        publish(db, cases, plan(db, cases)[1]["token"])


def test_session(tmp_path, monkeypatch):
    # Every response shares a clock tick. UUID order opposes submission order.
    from uuid import UUID

    monkeypatch.setattr(quiz, "instant", lambda: "2024-03-01T12:00:00+00:00")
    ticks = iter([4, 3, 2, 1])

    def fixed_id():
        return str(UUID(int=next(ticks)))

    s = Settings(tmp_path)
    seed(s)
    a, b, c = [f"politics-2023-00{i}" for i in (1, 2, 3)]
    uid = fixed_id()
    with connect(s) as db:
        preview = quiz.plan(db, "politics", uid, ids=[a, c])
        assert not preview["recorded"] and not quiz.history(db, "politics")
    with connect(s, write=True) as db:
        paper = quiz.plan(db, "政治", uid, start=True, ids=[a, c])
        assert preview["items"] == paper["items"]
        assert quiz.plan(db, "政治", uid, start=True, ids=[a, c]) == paper
        with pytest.raises(UserError):
            quiz.plan(db, "政治", uid, start=True, ids=[c, a])
        with pytest.raises(UserError):
            quiz.resume(db, "math", uid)
        with pytest.raises(UserError):
            quiz.plan(db, "政治", ids=[a])
    with pytest.raises(UserError), connect(s, write=True) as db:
        quiz.record(
            db, "政治", uid, "submit", [dict(slot=1, answer="A"), dict(slot=7, answer="invalid")]
        )
    with connect(s, write=True) as db:
        assert len(quiz.resume(db, "政治", uid)["items"]) == 2
        payload = [dict(slot=1, answer="A"), dict(slot=2, answer="A short argument.")]
        quiz.record(db, "政治", uid, "submit", payload)
        assert quiz.record(db, "政治", uid, "submit", payload)["results"][0]["replay"]
        assert quiz.review(db, "政治", uid)["pending"] == 1
        assert mastery(inventory(db, "政治"))["Method"]["practiced"] == 1
        assert mistakes(inventory(db, "政治"))[0]["reason"] == "missing"
        with pytest.raises(UserError):
            quiz.record(db, "政治", uid, "close", None)
        with pytest.raises(UserError):
            quiz.record(db, "政治", uid, "grade", [dict(slot=2, earned=5, steps={"bad": 3})])
        data = [
            dict(slot=2, earned=4, steps={"claim": 2, "support": 2}, credits={"Method/Logic": 0.6})
        ]
        quiz.record(db, "政治", uid, "grade", data)
        assert quiz.record(db, "政治", uid, "grade", data)["results"][0]["replay"]
        quiz.record(db, "政治", uid, "reflect", [dict(slot=1, reason="missed qualifier")])
        quiz.record(db, "政治", uid, "close", None)
        assert quiz.history(db, "政治")[0]["graded"] == 2
        assert quiz.plan(db, "政治", mode="weak")["items"][0]["qid"] == b
        from datetime import UTC, datetime

        assert not inventory(db, "政治", datetime(2024, 3, 1, 13, tzinfo=UTC))[a]["due"]
        assert inventory(db, "政治", datetime(2024, 3, 2, 13, tzinfo=UTC))[a]["due"]
        for status in ("reinforce", "resolved", "wrong"):
            retry = fixed_id()
            quiz.plan(db, "政治", retry, start=True, ids=[a])
            quiz.record(
                db,
                "政治",
                retry,
                "submit",
                [dict(slot=1, answer="CA" if status != "wrong" else "ABC")],
            )
            assert inventory(db, "政治")[a]["status"] == status
        stat = mastery(inventory(db, "政治"))["Method"]
        assert stat["practiced"] == 2 and stat["attempts"] == 5 and stat["band"] == "insufficient"


def test_schedule():
    day = date(2025, 1, 1)
    events = [(day, None)]
    assert track(events) == (day + timedelta(days=1), 0)
    tomorrow = day + timedelta(days=1)
    assert track([*events, (tomorrow, 1), (tomorrow, 1)]) == (day + timedelta(days=3), 1)
    assert track([*events, (tomorrow, 1), (tomorrow, 0.1)]) == (day + timedelta(days=2), 0)
