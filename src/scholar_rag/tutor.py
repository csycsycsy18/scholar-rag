"""Ground a lesson in evidence while withholding planned questions and related passages."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from .config import require
from .ingestion.documents import outline
from .ingestion.questions import view
from .learning.analysis import inventory, mastery, schedule
from .learning.recommend import identity, select
from .subjects import HINTS, matches, subject


def candidates(db, course, query=""):
    s = subject(course)
    query = query.casefold().strip()
    rows = mastery(inventory(db, s))
    coverage = {
        r["path"]: r["n"]
        for r in db.all(
            """SELECT path,count(*) AS n FROM outline_links
       JOIN heads USING(doc_key,revision) WHERE subject=? GROUP BY path""",
            (s,),
        )
    }
    return [
        dict(r, active_links=coverage.get(p, 0))
        for p, r in sorted(rows.items())
        if query in p.casefold()
    ]


def prepare(db, course, topic=None, *, uid=None, count=3, mode="adaptive"):
    s = subject(course)
    uid = identity(uid or uuid4())
    rows = inventory(db, s)
    require(rows, "No questions for this subject")
    stats = mastery(rows)
    if topic:
        options = [p for p in stats if topic.casefold() in p.casefold()]
        require(options, "Unknown topic. Use topics to locate an available path.")
        if topic not in options:
            require(len(options) == 1, "Ambiguous topic. Supply a full topic path.")
            topic = options[0]
    else:
        due = [v["path"] for v in schedule(db, s) if v["ready"]]
        available = [q for q in rows.values() if not q["busy"] and not q.get("historical")]
        require(available, "No free items for this subject")

        def priority(q):
            path = q["topics"][0]
            val = stats[path]["mastery_pct"]
            return (
                not q["due"],
                path not in due,
                val if val is not None and val < 85 else 85,
                q["tries"],
                q["qid"],
            )

        topic = min(available, key=priority)["topics"][0]
    planned = select(rows, uid, topic=topic, count=count, mode=mode)
    held = [q for q, _ in planned] + [q for q in rows.values() if q["busy"]]
    ids = {q["qid"] for q in held}
    passages = {(q["year"], q["material_id"]) for q in held if q.get("material_id")}
    relevant = [q for q in rows.values() if matches(topic, q["topics"])]
    free = [
        q
        for q in relevant
        if q["qid"] not in ids
        and (q["year"], q.get("material_id")) not in passages
        and not q.get("historical")
    ]
    free.sort(key=lambda q: (-q["failures"], q["qid"]))
    return dict(
        subject=s,
        path=topic,
        steps=HINTS[s],
        mastery=stats[topic],
        evidence=outline(db, s, topic),
        due=sum(q["due"] for q in relevant),
        preview=[q["qid"] for q, _ in planned],
        id=uid,
        recorded=False,
        examples=[view(q, topics=True) for q in free[:1]],
        guidance="Use original examples if all matching items are reserved. Do not reveal the quiz.",
    )


def event(db, course, path, uid, kind):
    s = subject(course)
    uid = identity(uid)
    require(kind in ("learned", "reviewed"), "Unknown event")
    require(db.one("SELECT 1 FROM topics WHERE subject=? AND path=?", (s, path)), "Unknown path")
    prior = db.one("SELECT * FROM review_events WHERE id=?", (uid,))
    if prior:
        require(
            (prior["subject"], prior["path"], prior["event"]) == (s, path, kind),
            "Event ID conflict",
        )
        return dict(prior, replay=True)
    day = datetime.now(UTC).date().isoformat()
    db.execute("INSERT INTO review_events VALUES(?,?,?,?,?)", (uid, s, path, day, kind))
    return dict(id=uid, day=day, subject=s, path=path, event=kind, replay=False)
