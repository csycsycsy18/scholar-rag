"""Adaptive selection over a single subject, deterministic for a preview ID."""

from __future__ import annotations

from collections import Counter
from hashlib import sha256
from uuid import UUID

from ..config import require
from ..subjects import matches
from .analysis import mastery


def identity(value) -> str:
    try:
        return str(UUID(str(value)))
    except (ValueError, AttributeError) as exc:
        from ..config import UserError

        raise UserError("Supply an explicit UUID") from exc


def select(
    rows,
    uid,
    *,
    count=3,
    mode="adaptive",
    topic=None,
    kind=None,
    historical=False,
    ids=None,
    group=None,
    due_only=False,
):
    uid = identity(uid)
    require(type(count) is int and 1 <= count <= 60, "Choose 1-60 questions")
    require(mode in ("new", "adaptive", "weak", "review"), "Unsupported selection strategy")
    require(not due_only or mode == "review", "Use due-only with review mode")
    require(not ids or not group, "Choose IDs or a passage, not both")
    require(not (ids or group) or mode == "adaptive", "Explicit sets do not accept a strategy")
    if group:
        ids = [
            k
            for k, q in rows.items()
            if q.get("material_id") and f"{q['year']}/{q['material_id']}" == group
        ]
        require(ids, "Unknown passage")

    def allowed(q):
        return not q["busy"] and (not kind or q["kind"] == kind) and matches(topic, q["topics"])

    if ids:
        require(1 <= len(ids) <= 60 and len(set(ids)) == len(ids), "Invalid or repeated IDs")
        require(
            all(i in rows and allowed(rows[i]) for i in ids),
            "Unknown, out of scope or occupied item",
        )
        return [(rows[i], "explicit") for i in ids]
    pool = [
        q
        for q in rows.values()
        if allowed(q) and (historical or not q.get("historical") or mode == "review")
    ]
    errors = sorted(
        [q for q in pool if q["status"] in ("wrong", "reinforce")],
        key=lambda q: (q["due_at"], -q["failures"], q["qid"]),
    )
    if mode == "review":
        return [(q, "due" if q["due"] else "review") for q in errors if q["due"] or not due_only][
            :count
        ]
    stats = mastery(rows)

    def gap(q):
        best = 0.0
        for idx, label in enumerate(q["topics"]):
            stat = stats[label]
            pct = stat["mastery_pct"]
            if pct is not None and pct < 85:
                best = max(best, (1 - pct / 100) * (0.5 if idx else 1))
        return best

    due = [q for q in errors if q["due"]]
    chosen = [(q, "due") for q in due[: max(1, round(0.4 * count))]] if mode == "adaptive" else []
    fresh = [q for q in pool if not q["tries"] and (mode != "weak" or gap(q))]
    freq: Counter = Counter()

    def priority(q):
        score = gap(q) if mode != "new" else 0
        tie = sha256(f"{uid}/{q['qid']}".encode()).digest()
        return score - 0.6 * freq[q["topics"][0]], tie

    while fresh and len(chosen) < count:
        q = max(fresh, key=priority)
        freq[q["topics"][0]] += 1
        chosen.append((q, "transfer" if mode != "new" and gap(q) else "new"))
        fresh.remove(q)
    if mode == "adaptive":
        used = {q["qid"] for q, _ in chosen}
        chosen.extend((q, "due") for q in due if q["qid"] not in used)
    return chosen[:count]
