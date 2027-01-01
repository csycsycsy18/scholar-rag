"""Explicit starts, redacted question views and idempotent, atomic grading batches."""

from __future__ import annotations

import json
from uuid import uuid4

from ..common import dump, instant, number, text
from ..config import require
from ..ingestion.questions import fetch, normalize_answer, view
from ..subjects import subject
from .analysis import inventory
from .recommend import identity, select


def _quiz(db, s, uid):
    return db.must("SELECT * FROM quizzes WHERE subject=? AND id=?", (s, uid))


def _items(db, s, uid):
    return db.all(
        """SELECT i.slot,i.qid,a.submitted,a.response,a.earned,a.credits,a.reason,a.feedback
        FROM items i LEFT JOIN attempts a USING(subject,id,slot)
        WHERE i.subject=? AND i.id=? ORDER BY i.slot""",
        (s, uid),
    )


def _paper(s, uid, items, total, recorded, closed=False):
    questions = []
    seen = set()
    for slot, q in items:
        r = view(q)
        group = (r["year"], r.get("material_id"))
        if group in seen:
            r.pop("material", None)
        seen.add(group)
        questions.append(dict(r, slot=slot))
    return dict(id=uid, subject=s, total=total, recorded=recorded, closed=closed, items=questions)


def resume(db, course, uid):
    s = subject(course)
    uid = identity(uid)
    h = _quiz(db, s, uid)
    items = _items(db, s, uid)
    rows = fetch(db, s)
    return _paper(
        s,
        uid,
        [
            (item["slot"], rows[item["qid"]])
            for item in items
            if not item["submitted"] and not h["closed"]
        ],
        len(items),
        True,
        bool(h["closed"]),
    )


def plan(db, course, uid=None, *, start=False, **options):
    s = subject(course)
    require(not start or uid, "Explicit start requires the preview ID or a new UUID")
    uid = identity(uid or uuid4())
    existing = db.one("SELECT * FROM quizzes WHERE id=?", (uid,))
    if existing:
        require(
            existing["subject"] == s and json.loads(existing["config"]) == options,
            "The ID has different parameters",
        )
        return resume(db, s, uid)
    chosen = select(inventory(db, s), uid, **options)
    if start:
        require(chosen, "No eligible questions in this scope; no quiz recorded")
        db.execute("INSERT INTO quizzes VALUES(?,?,?,?,NULL)", (uid, s, dump(options), instant()))
        db.many(
            "INSERT INTO items VALUES(?,?,?,?,?)",
            [(s, uid, n, q["qid"], why) for n, (q, why) in enumerate(chosen, 1)],
        )
    return _paper(s, uid, [(n, q) for n, (q, _) in enumerate(chosen, 1)], len(chosen), start)


def _mark(q, answer):
    target = q["answer"]
    if answer == target:
        return q["possible"], None
    if q["kind"] == "multiple":
        missed = set(target) - set(answer)
        extra = set(answer) - set(target)
        return 0, ("mixed" if missed and extra else "missing" if missed else "extra")
    return 0, "incorrect"


def _grade(q, obj):
    score = number(obj.get("earned"), q["possible"])
    if "comment" in obj:
        text(obj["comment"], 4000)
    if "steps" in obj:
        steps = obj["steps"]
        require(isinstance(steps, dict) and 0 < len(steps) <= 40, "Invalid rubric")
        for label in steps:
            text(label, 80)
        require(
            abs(sum(number(v, q["possible"]) for v in steps.values()) - score) < 1e-6,
            "Step scores must sum to earned",
        )
    overrides = obj.get("credits", {})
    require(isinstance(overrides, dict) and set(overrides) <= set(q["topics"]), "Wrong topic")
    return score, {p: number(overrides.get(p, score / q["possible"]), 1) for p in q["topics"]}


def record(db, course, uid, action, payload):
    """Call inside a write transaction. Invalid later rows roll back earlier ones."""
    uid = identity(uid)
    s = subject(course)
    quiz = _quiz(db, s, uid)
    rows = fetch(db, s)
    items = {r["slot"]: r for r in _items(db, s, uid)}
    if action == "close":
        require(
            not any(r["submitted"] and r["earned"] is None for r in items.values()),
            "Grade pending responses first",
        )
        db.execute(
            "UPDATE quizzes SET closed=? WHERE subject=? AND id=? AND closed IS NULL",
            (instant(), s, uid),
        )
        return dict(id=uid, closed=True)
    allowed = {
        "submit": {"answer", "seconds"},
        "grade": {"earned", "steps", "comment", "credits"},
        "reflect": set(),
    }
    require(
        action in allowed and isinstance(payload, list) and 1 <= len(payload) <= len(items),
        "Expected a bounded answer array",
    )
    seen = set()
    results = []
    for obj in payload:
        require(
            isinstance(obj, dict) and set(obj) <= allowed[action] | {"slot", "reason"},
            "Unexpected payload field",
        )
        slot = obj.get("slot")
        require(
            type(slot) is int and slot in items and slot not in seen, "Invalid or repeated slot"
        )
        seen.add(slot)
        r = items[slot]
        q = rows[r["qid"]]
        reason = text(obj["reason"]) if "reason" in obj else None
        keys = (s, uid, slot)
        replay = False
        score = r["earned"]
        if action == "reflect":
            require(
                reason and score is not None and score < q["possible"],
                "Only missed graded items can be annotated",
            )
            replay = reason == r["reason"]
            require(
                replay or r["reason"] in (None, "incorrect", "missing", "extra", "mixed"),
                "Existing reason differs",
            )
            if not replay:
                db.execute(
                    "UPDATE attempts SET reason=? WHERE subject=? AND id=? AND slot=?",
                    (reason, *keys),
                )
        elif action == "submit":
            answer = normalize_answer(q, obj.get("answer"))
            saved = {"answer": answer}
            if "seconds" in obj:
                saved["seconds"] = number(obj["seconds"], 86400)
            if reason:
                saved["reason"] = reason
            if r["submitted"]:
                require(saved == json.loads(r["response"]), "Existing submission differs")
                replay = True
            else:
                require(not quiz["closed"], "Quiz is closed")
                credits = None
                if q["kind"] != "manual":
                    score, auto = _mark(q, answer)
                    credits = dump(dict.fromkeys(q["topics"], score / q["possible"]))
                    reason = (reason or auto) if score < q["possible"] else None
                db.execute(
                    """INSERT INTO attempts(subject,id,slot,submitted,response,earned,credits,reason,event_order)
                              VALUES(?,?,?,?,?,?,?,?,(SELECT coalesce(max(event_order),0)+1 FROM attempts))""",
                    (*keys, instant(), dump(saved), score, credits, reason),
                )
        else:
            require(r["submitted"] and q["kind"] == "manual", "Grade a submitted manual item only")
            score, custom = _grade(q, obj)
            if r["feedback"]:
                require(json.loads(r["feedback"]) == obj, "Existing assessment differs")
                replay = True
            else:
                require(not quiz["closed"], "Quiz is closed")
                reason = (reason or r["reason"]) if score < q["possible"] else None
                db.execute(
                    """UPDATE attempts SET earned=?,credits=?,feedback=?,reason=?
                     WHERE subject=? AND id=? AND slot=?""",
                    (score, dump(custom), dump(obj), reason, *keys),
                )
        results.append(
            dict(
                slot=slot,
                state="pending" if score is None else "graded",
                earned=score,
                possible=q["possible"],
                replay=replay,
            )
        )
    return dict(id=uid, results=results)


def review(db, course, uid):
    s = subject(course)
    uid = identity(uid)
    h = _quiz(db, s, uid)
    items = _items(db, s, uid)
    bank = fetch(db, s)
    for r in items:
        if r["submitted"]:
            r["topics"] = bank[r["qid"]]["topics"]
            for k in ("response", "feedback", "credits"):
                if r[k] is not None:
                    r[k] = json.loads(r[k])
        r["possible"] = bank[r["qid"]]["possible"]
    graded = [i for i in items if i["earned"] is not None]
    return dict(
        id=uid,
        subject=s,
        items=items,
        total=len(items),
        closed=bool(h["closed"]),
        graded=len(graded),
        pending=sum(bool(i["submitted"]) for i in items) - len(graded),
        earned=sum(i["earned"] for i in graded),
        possible_graded=sum(i["possible"] for i in graded),
    )


def history(db, course, limit=20):
    require(1 <= limit <= 100, "Invalid limit")
    return db.all(
        """SELECT q.id, q.started,q.closed,count(*) AS total,count(a.submitted) AS answered,
        count(a.earned) AS graded,sum(a.earned) AS earned FROM quizzes q JOIN items i USING(subject,id)
        LEFT JOIN attempts a USING(subject,id,slot) WHERE q.subject=?
        GROUP BY q.id,q.started,q.closed ORDER BY q.started DESC,q.id LIMIT ?""",
        (subject(course), limit),
    )
