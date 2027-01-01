"""Independent vector channels. Model, dimensions and input are all cache identity."""

from __future__ import annotations

import json
from collections import Counter

from ..common import dump, fingerprint
from ..config import require
from ..database import connect
from ..ingestion.questions import fetch
from .ollama import Encoder, Ollama, normalized


def representations(q):
    head = q["subject"] + " " + q["kind"] + "\n"
    stem = q["stem"] + "\n" + " ".join(q.get("choices", {}).values())
    topic = " ".join(q["topics"])
    material = q.get("material", "")
    # Keep the base channels usable prior to grading. Only the solution channel sees keys or rationale.
    values = {
        "combined": head + topic + "\n" + stem + "\n" + material[:1200],
        "stem": head + stem,
        "topic": head + topic,
        "material": material,
        "method": q.get("method"),
        "figure": q.get("caption"),
        "solution": q.get("solution"),
    }
    return {k: v for k, v in values.items() if v}


def chunk_ref(doc):
    return f"{doc['digest']}:{doc['seq']}"


def catalogue(db):
    inputs = {}
    for qid, q in fetch(db).items():
        for route, value in representations(q).items():
            inputs["question", qid, route] = value
    for row in db.all("SELECT digest,seq,heading,body FROM chunks ORDER BY digest,seq"):
        inputs["chunk", chunk_ref(row), "body"] = row["heading"] + "\n" + row["body"]
    return inputs


def plan(db, settings):
    inputs = catalogue(db)
    lookup = {}
    text_by_hash = {}
    for key, raw in inputs.items():
        sig = fingerprint(["text-v1", raw.replace("\r\n", "\n")])
        lookup[key] = sig
        text_by_hash[sig] = raw
    args = (settings.model, settings.dimensions)
    saved = {
        row["signature"]
        for row in db.all("SELECT signature FROM vectors WHERE model=? AND dims=?", args)
    }
    linked = {
        (r["entity"], r["ref"], r["channel"]): r["signature"]
        for r in db.all(
            "SELECT entity,ref,channel,signature FROM representations WHERE model=? AND dims=?",
            args,
        )
    }
    missing = {k: v for k, v in text_by_hash.items() if k not in saved}
    joins = {k: v for k, v in lookup.items() if linked.get(k) != v}
    report = {
        "model": settings.model,
        "dimensions": settings.dimensions,
        "channels": dict(Counter(k[2] for k in inputs)),
        "representations": len(inputs),
        "links_to_write": len(joins),
        "to_encode": len(missing),
        "reused": len(inputs) - len(missing),
        "token": fingerprint(
            [args, sorted(lookup.items()), sorted(joins.items()), sorted(missing)]
        ),
    }
    return report, missing, joins


def build(settings, provider: Encoder | None = None, *, apply=False):
    with connect(settings) as db:
        report, missing, joins = plan(db, settings)
    if not apply or not joins:
        return {**report, "applied": False}
    model = provider or Ollama(settings)
    encoded = {}
    keys = list(missing)
    for start in range(0, len(keys), 8):
        batch = keys[start : start + 8]
        vs = model.encode([missing[k] for k in batch])
        require(len(vs) == len(batch), "Incomplete batch")
        for k, v in zip(batch, vs, strict=True):
            encoded[k] = dump(normalized(v, settings.dimensions))
    with connect(settings, write=True) as db:
        require(
            plan(db, settings)[0]["token"] == report["token"],
            "Catalogue changed during indexing. Retry.",
        )
        placeholder = "CAST(? AS public.vector)" if db.postgres else "?"
        db.many(
            "INSERT INTO vectors VALUES(?,?,?," + placeholder + ")",
            [(settings.model, settings.dimensions, k, v) for k, v in encoded.items()],
        )
        db.many(
            """INSERT INTO representations VALUES(?,?,?,?,?,?)
            ON CONFLICT(entity,ref,channel,model,dims) DO UPDATE SET signature=excluded.signature""",
            [(*key, settings.model, settings.dimensions, sig) for key, sig in joins.items()],
        )
        require(plan(db, settings)[0]["links_to_write"] == 0, "Incomplete vector index")
    return {**report, "applied": True}


def scores(db, settings, entity, allowed, *, query_vector=None, seed=None):
    require((query_vector is None) != (seed is None), "Give exactly one query or seed")
    targets = {}
    if seed:
        for r in db.all(
            """SELECT channel,CAST(embedding AS TEXT) AS vec FROM representations
             JOIN vectors USING(model,dims,signature) WHERE model=? AND dims=? AND entity=? AND ref=?""",
            (settings.model, settings.dimensions, entity, seed),
        ):
            if r["channel"] in allowed:
                targets[r["channel"]] = normalized(json.loads(r["vec"]), settings.dimensions)
        require(targets, "Seed has no embeddings. Run index.")
    else:
        targets["query"] = normalized(query_vector, settings.dimensions)
    result: dict[str, dict[str, float]] = {}
    for channel in sorted(allowed):
        target = targets.get(channel, targets.get("combined", targets.get("query")))
        if target is None:
            continue
        statement = """ FROM representations JOIN vectors USING(model,dims,signature)
           WHERE model=? AND dims=? AND entity=? AND channel=?"""
        args = (settings.model, settings.dimensions, entity, channel)
        if db.postgres:
            rows = db.all(
                "SELECT ref,1-(embedding OPERATOR(public.<=>) CAST(? AS public.vector)) AS similarity"
                + statement,
                (dump(target), *args),
            )
        else:
            rows = db.all("SELECT ref,embedding" + statement, args)
            for r in rows:
                v = normalized(json.loads(r["embedding"]), settings.dimensions)
                r["similarity"] = sum(a * b for a, b in zip(v, target, strict=True))
        for r in rows:
            result.setdefault(r["ref"], {})[channel] = r["similarity"]
    return result
