"""Latest graded evidence for mastery. Keep raw attempts to calculate recovery and recurrence."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from ..ingestion.questions import fetch
from ..subjects import ancestors, subject

GAPS = (1, 2, 4, 7, 16, 30)


def inventory(db, course, now=None):
    s = subject(course)
    now = now or datetime.now(UTC)
    rows = fetch(db, s)
    for q in rows.values():
        q.update(
            tries=0,
            failures=0,
            streak=0,
            credits={},
            status="new",
            busy=False,
            due=False,
            due_at=None,
            evidence=[],
        )
    for entry in db.all(
        """SELECT i.qid,q.closed,a.submitted,a.earned,a.reason,a.credits
        FROM items i JOIN quizzes q USING(subject,id) LEFT JOIN attempts a USING(subject,id,slot)
        WHERE i.subject=? ORDER BY a.event_order""",
        (s,),
    ):
        item = rows[entry["qid"]]
        score = entry["earned"]
        if score is None:
            item["busy"] |= entry["closed"] is None or entry["submitted"] is not None
            continue
        at = datetime.fromisoformat(entry["submitted"])
        item.update(
            tries=item["tries"] + 1,
            last_score=score,
            credits=json.loads(entry["credits"]),
            last_at=at.isoformat(),
        )
        item["evidence"].append((at.date(), item["credits"][item["topics"][0]]))
        if score + 1e-6 < item["possible"]:
            item.update(
                failures=item["failures"] + 1,
                streak=0,
                reason=entry["reason"],
                missed_at=at.isoformat(),
            )
        else:
            item["streak"] += 1
        if not item["failures"]:
            item["status"] = "correct"
        elif item["streak"] >= 2:
            item.update(status="resolved", due=False, due_at=None)
        else:
            due = at + timedelta(days=3 if item["streak"] else 1)
            item.update(
                status="reinforce" if item["streak"] else "wrong",
                due=due <= now,
                due_at=due.isoformat(),
            )
    return rows


def mistakes(rows, include_resolved=False, due_only=False):
    keys = (
        "qid",
        "topics",
        "tries",
        "failures",
        "reason",
        "missed_at",
        "status",
        "last_score",
        "possible",
        "streak",
        "due",
        "due_at",
        "busy",
    )
    hits = [
        {k: q[k] for k in keys}
        for q in rows.values()
        if q["failures"]
        and (include_resolved or q["status"] != "resolved")
        and (not due_only or q["due"])
    ]
    return sorted(hits, key=lambda r: (not r["due"], r["due_at"] or "z", -r["failures"]))


def mastery(rows):
    stats: dict[str, dict] = {}
    for q in rows.values():
        weights: dict[str, float] = defaultdict(float)
        points: dict[str, float] = defaultdict(float)
        for i, label in enumerate(q["topics"]):
            weight = 0.5 / (len(q["topics"]) - 1) if i else 1.0
            for path in ancestors(label):
                weights[path] += weight
                points[path] += weight * q["credits"].get(label, 0)
        for path, weight in weights.items():
            row = stats.setdefault(
                path,
                dict(
                    path=path, available=0, practiced=0, attempts=0, active=0, total=0.0, earned=0.0
                ),
            )
            row["available"] += 1
            if q["tries"]:
                row["practiced"] += 1
                row["attempts"] += q["tries"]
                row["active"] += int(q["status"] in ("wrong", "reinforce"))
                row["total"] += min(weight, 1)
                row["earned"] += min(weight, 1) * points[path] / weight
    for row in stats.values():
        total = row.pop("total")
        earned = row.pop("earned")
        pct = round(100 * earned / total, 2) if total else None
        row.update(
            coverage_pct=round(100 * row["practiced"] / row["available"], 2),
            mastery_pct=pct,
            band="unknown"
            if pct is None
            else "insufficient"
            if row["practiced"] < 3
            else "weak"
            if pct < 60
            else "reinforce"
            if pct < 85
            else "stable",
        )
    return stats


def overview(db, course):
    rows = inventory(db, course)
    weak = [v for v in mastery(rows).values() if v["band"] in ("weak", "reinforce")]
    return dict(
        total=len(rows),
        practiced=sum(bool(r["tries"]) for r in rows.values()),
        attempts=sum(r["tries"] for r in rows.values()),
        busy=sum(r["busy"] for r in rows.values()),
        due=sum(r["due"] for r in rows.values()),
        active=len(mistakes(rows)),
        weak=sorted(weak, key=lambda v: v["mastery_pct"])[:3],
    )


def track(events):
    """A day can promote a point once; multiple attempts count at the weakest credit."""
    evidence = defaultdict(list)
    for day, grade in events:
        evidence[day].append(grade)
    stage = 0
    due = None
    for day, values in sorted(evidence.items()):
        value = min((g for g in values if g is not None), default=None)
        if value is not None and value < 0.60:
            stage = 0
            due = day + timedelta(days=1)
        elif value is not None and value < 0.85:
            stage = max(0, stage - 1)
            fallback = day + timedelta(days=min(GAPS[stage], 2))
            due = min(fallback, due) if due and due > day else fallback
        elif not due or day >= due:
            stage = min(stage + int(due is not None), len(GAPS) - 1)
            due = day + timedelta(days=GAPS[stage])
    return due, stage


def schedule(db, course, today: date | None = None):
    today = today or datetime.now(UTC).date()
    events = defaultdict(list)
    for r in db.all("SELECT path,day FROM review_events WHERE subject=?", (subject(course),)):
        when = date.fromisoformat(r["day"])
        if when <= today:
            events[r["path"]].append((when, None))
    for q in inventory(db, course).values():
        for d, score in q["evidence"]:
            if d <= today:
                events[q["topics"][0]].append((d, score))
    out = []
    for path, history in events.items():
        due, stage = track(history)
        if due:
            out.append(
                dict(
                    path=path,
                    due=due.isoformat(),
                    days_overdue=max(0, (today - due).days),
                    ready=due <= today,
                    stage=stage,
                )
            )
    return sorted(out, key=lambda r: (r["due"], r["path"]))
