"""Question normalization, import previews, shared materials and answer-safe views."""

from __future__ import annotations

import json
import re
import unicodedata

from ..common import dump, fingerprint, number, sha, text
from ..config import require
from ..subjects import ancestors, subject
from .pdf import box4, crop

FIELDS = {
    "subject",
    "year",
    "number",
    "stem",
    "choices",
    "kind",
    "answer",
    "solution",
    "topics",
    "method",
    "caption",
    "material_id",
    "material",
    "possible",
    "historical",
    "regions",
    "source",
}


def normalize_answer(question, raw):
    val = text(raw, 16_000)
    kind = question["kind"]
    if kind == "manual":
        return val
    v = re.sub(r"[\s,，、/]+", "", unicodedata.normalize("NFKC", val).upper())
    if kind == "boolean":
        v = {"TRUE": "T", "FALSE": "F", "正确": "T", "错误": "F"}.get(v, v)
        require(v in ("T", "F"), "Expected T or F")
        return v
    require(
        v and len(set(v)) == len(v) and set(v) <= set(question["choices"]),
        "Invalid or duplicate choice",
    )
    require(kind == "multiple" or len(v) == 1, "Expected a single option")
    return "".join(sorted(v))


def normalize(data: dict) -> dict:
    require(isinstance(data, dict) and not (set(data) - FIELDS), "Unsupported question field")
    q = dict(data)
    q["subject"] = subject(q.get("subject", ""))
    year, seq = q.get("year"), q.get("number")
    require(
        type(year) is int and 1900 <= year <= 2200 and type(seq) is int and 1 <= seq <= 500,
        "Invalid year or item number",
    )
    q["qid"] = f"{q['subject']}-{year}-{seq:03d}"
    q["stem"] = text(q.get("stem"), 16000)
    q["source"] = text(q.get("source"), 240)
    labels = q.get("topics", [])
    require(
        isinstance(labels, list) and 1 <= len(labels) <= 15,
        "Provide one primary topic and optional secondary topics",
    )
    q["topics"] = [ancestors(label)[-1] for label in labels]
    require(len(set(q["topics"])) == len(labels), "Duplicate topics")
    kind = q.get("kind")
    require(kind in ("single", "multiple", "manual", "boolean"), "Unrecognized question kind")
    q["possible"] = number(q.get("possible", 1))
    require(q["possible"] > 0, "Maximum score must be positive")
    if kind in ("single", "multiple"):
        choices = q.get("choices", {})
        require(
            isinstance(choices, dict)
            and 2 <= len(choices) <= 10
            and all(re.fullmatch("[A-J]", k) for k in choices),
            "Label choices A to J",
        )
        q["choices"] = {k: text(v, 5000) for k, v in choices.items()}
    else:
        require(not q.get("choices"), "Unexpected choice list")
    if kind != "manual":
        q["answer"] = normalize_answer(q, q.get("answer"))
        require(
            kind != "multiple" or len(q["answer"]) >= 2,
            "Multiple choice needs two or more correct options",
        )
    elif q.get("answer") is not None:
        q["answer"] = text(q["answer"], 16000)
    for attr in ("solution", "method", "caption"):
        if attr in q:
            q[attr] = text(q[attr], 16000)
    require(type(q.get("historical", False)) is bool, "historical must be boolean")
    if "material_id" in q or "material" in q:
        q["material_id"] = text(q.get("material_id"), 120)
        q["material"] = text(q.get("material"), 32000)
    regions = q.get("regions", [])
    require(isinstance(regions, list) and len(regions) <= 30, "Too many regions")
    for r in regions:
        require(
            isinstance(r, dict) and set(r) == {"digest", "page", "role", "box"}, "Invalid region"
        )
        require(
            re.fullmatch("[0-9a-f]{64}", text(r["digest"], 64))
            and type(r["page"]) is int
            and 1 <= r["page"] <= 300
            and r["role"] in ("question", "material", "solution"),
            "Invalid PDF reference",
        )
        box4(r["box"])
    return q


def plan(db, rows):
    require(
        isinstance(rows, list) and 1 <= len(rows) <= 5000,
        "Provide a nonempty question array (maximum 5,000)",
    )
    seen = set()
    batch = []
    groups = {}
    for item in rows:
        q = normalize(item)
        qid = q["qid"]
        require(qid not in seen, "Duplicate question in one import")
        seen.add(qid)
        digest = fingerprint(q)
        prior = db.one("SELECT fingerprint FROM questions WHERE qid=?", (qid,))
        require(
            prior is None or prior["fingerprint"] == digest,
            "Conflicting question ID. Keep the original and review the new source.",
        )
        if "material_id" in q:
            key = (q["subject"], q["year"], q["material_id"])
            if key not in groups:
                saved = db.one(
                    "SELECT body FROM materials WHERE subject=? AND exam_year=? AND label=?", key
                )
                groups[key] = saved["body"] if saved else q["material"]
            require(groups[key] == q["material"], "Material differs within the same group")
        for region in q.get("regions", []):
            require(
                db.one(
                    """SELECT 1 FROM sources s JOIN revisions r USING(digest)
                JOIN chunks c USING(digest) WHERE s.digest=? AND s.media='pdf' AND r.subject=? AND c.page=?""",
                    (region["digest"], q["subject"], region["page"]),
                ),
                "Missing PDF page for this subject",
            )
        batch.append((q, digest, prior is None))
    return batch, {
        "token": fingerprint([(q["qid"], digest, fresh) for q, digest, fresh in batch]),
        "total": len(batch),
        "new": sum(fresh for _, _, fresh in batch),
    }


def publish(db, rows, token):
    batch, receipt = plan(db, rows)
    require(receipt["token"] == token, "Stale question preview")
    for q, digest, fresh in batch:
        if not fresh:
            continue
        s, y, n, qid = q["subject"], q["year"], q["number"], q["qid"]
        label = q.get("material_id")
        if label:
            db.execute(
                "INSERT INTO materials VALUES(?,?,?,?) ON CONFLICT DO NOTHING",
                (s, y, label, q.pop("material")),
            )
        regions = q.pop("regions", [])
        db.execute(
            "INSERT INTO questions VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                qid,
                s,
                y,
                n,
                q["kind"],
                q["possible"],
                label,
                int(q.get("historical", False)),
                dump(q),
                digest,
            ),
        )
        for i, path in enumerate(q["topics"], 1):
            db.many(
                "INSERT INTO topics VALUES(?,?) ON CONFLICT DO NOTHING",
                [(s, t) for t in ancestors(path)],
            )
            db.execute("INSERT INTO links VALUES(?,?,?,?)", (s, qid, i, path))
        for i, r in enumerate(regions, 1):
            db.execute(
                "INSERT INTO regions VALUES(?,?,?,?,?,?,?)",
                (s, qid, i, r["digest"], r["page"], r["role"], dump(r["box"])),
            )
    return receipt


def fetch(db, course=None):
    scope = " WHERE q.subject=?" if course else ""
    params = [subject(course)] if course else []
    records = db.all(
        """SELECT q.qid,q.payload,m.body FROM questions q LEFT JOIN materials m
          ON m.subject=q.subject AND m.exam_year=q.exam_year AND m.label=q.material_id"""
        + scope
        + " ORDER BY q.qid",
        params,
    )
    result = {}
    for r in records:
        q = json.loads(r["payload"])
        if r["body"] is not None:
            q["material"] = r["body"]
        result[r["qid"]] = q
    for region in db.all(
        """SELECT q.qid,r.digest,r.page,r.role,r.box FROM questions q JOIN regions r USING(subject,qid)"""
        + scope
        + " ORDER BY q.qid,r.ordinal",
        params,
    ):
        q = result[region.pop("qid")]
        region["box"] = json.loads(region["box"])
        q.setdefault("regions", []).append(region)
    return result


def view(q, *, solution=False, topics=False):
    keys = [
        "qid",
        "subject",
        "year",
        "number",
        "stem",
        "kind",
        "choices",
        "possible",
        "material_id",
        "material",
        "historical",
        "source",
    ]
    if topics:
        keys += ["topics", "method", "caption"]
    if solution:
        keys += ["answer", "solution"]
    out = {k: q[k] for k in keys if k in q}
    if q.get("regions"):
        out["regions"] = [r for r in q["regions"] if solution or r["role"] != "solution"]
    return out


def render(db, selected, directory):
    """Render referenced regions only. Repeated shared material reuses the same image."""
    saved = {}
    for item in selected:
        for region in item.get("regions", []):
            key = fingerprint(region)
            if key not in saved:
                raw = bytes(
                    db.scalar(
                        "SELECT raw FROM sources WHERE digest=? AND media='pdf'",
                        (region["digest"],),
                    )
                )
                require(sha(raw) == region["digest"], "Stored PDF failed integrity check")
                image = crop(raw, region["page"], region["box"])
                directory.mkdir(mode=0o700, parents=True, exist_ok=True)
                dest = directory / (key + ".png")
                if not dest.exists():
                    with dest.open("xb") as file:
                        image.save(file, format="PNG")
                require(not dest.is_symlink(), "Unexpected link in image cache")
                saved[key] = str(dest)
            item.setdefault("images", []).append(saved[key])
    return selected
