"""Query-time fusion. Numeric channel scores are kept separate from raw question text."""

from __future__ import annotations

import math
import re
from collections import defaultdict

from ..common import text
from ..config import UserError, require
from ..embedding.index import chunk_ref, scores
from ..embedding.ollama import Ollama
from ..ingestion import documents, questions
from ..subjects import matches, subject
from .lexical import bm25, expand
from .reranker import load

PUBLIC = {
    "combined": 1.65,
    "bm25": 1.15,
    "topic": 1.15,
    "stem": 1.0,
    "material": 0.65,
    "solution": 0.50,
    "method": 0.35,
}
COMPUTING = {"combined": 1.0, "bm25": 0.7, "stem": 0.9, "topic": 0.7, "solution": 0.55}
MODES = sorted({"hybrid", "rrf", "bm25", "figure", *PUBLIC})
VISUAL = re.compile("图形|图示|图中|拓扑|波形|时序图|配图|图像|图表|diagram|figure", re.I)


def fuse(signals, weights, constant, depth):
    """Competition ranking gives all candidates in a tie the same contribution."""
    totals: dict[str, float] = defaultdict(float)
    for channel, w in weights.items():
        active = [
            (ref, entry[channel])
            for ref, entry in signals.items()
            if channel in entry and (channel != "bm25" or entry[channel] > 0)
        ]
        last, rank = None, 0
        for idx, (ref, score) in enumerate(sorted(active, key=lambda r: (-r[1], r[0])), 1):
            if score != last:
                last, rank = score, idx
            if rank > depth:
                break
            totals[ref] += w / (constant + rank)
    order = sorted(totals, key=lambda ref: (-totals[ref], -signals[ref].get("bm25", 0), ref))
    return order, dict(totals)


def _passage(q):
    return (q["year"], q["material_id"]) if q.get("material_id") else None


def _lex(q):
    return "\n".join(
        [
            q["stem"],
            *q.get("choices", {}).values(),
            *q["topics"],
            q.get("material", ""),
            q.get("caption", ""),
        ]
    )


def _pair(q):
    return "\n".join(
        [
            q["subject"],
            q["kind"],
            q["topics"][0],
            q["stem"][:520],
            " ".join(q.get("choices", {}).values())[:180],
            q.get("material", "")[:240],
        ]
    )


def _vectors(db, settings, entity, query, channels, provider=None, seed=None):
    if not seed:
        encoder = provider or Ollama(settings)
        instruction = "Instruct: 根据问题检索相关的学习资料或练习题。\nQuery: "
        vector = encoder.encode([instruction + query])[0]
    else:
        vector = None
    return scores(db, settings, entity, channels, seed=seed, query_vector=vector)


def _neural(query, items, ranked, signals, course, scorer):
    top = ranked[:20]
    logits = scorer(query, [_pair(items[key]) for key in top])
    require(
        len(logits) == len(top) and all(math.isfinite(v) for v in logits),
        "Invalid re-ranking output",
    )
    for key, logit in zip(top, logits, strict=True):
        signals[key]["bge"] = logit
    original = {v: i for i, v in enumerate(top)}
    if course == "cs":
        # For image-only choices preserve the candidate slot if no text alternatives exist.
        fixed = {
            key
            for key in top
            if any(r["role"] != "solution" for r in items[key].get("regions", []))
            and items[key]["kind"] in ("single", "multiple")
            and all(
                v in (k, "图", "图片", "[image]") for k, v in items[key].get("choices", {}).items()
            )
        }
        movable = iter(
            sorted(
                (key for key in top if key not in fixed),
                key=lambda k: -(signals[k]["bge"] - 0.55 * math.log(original[k] + 1)),
            )
        )
        order = [k if k in fixed else next(movable) for k in top]
    else:
        neural = sorted(top, key=lambda k: -signals[k]["bge"])
        dense = sorted(top, key=lambda k: -signals[k].get("combined", 0))

        def priority(k):
            value = 1.25 / (8 + neural.index(k)) + 1 / (8 + original[k])
            if "combined" in signals[k]:
                value += 0.85 / (8 + dense.index(k))
            return -value

        order = sorted(top, key=priority)
    return order + ranked[len(top) :]


def search(
    db,
    settings,
    course,
    query="",
    *,
    mode="hybrid",
    qid=None,
    related=None,
    topic=None,
    year=None,
    kind=None,
    limit=5,
    solution=False,
    with_topics=False,
    distinct=False,
    explain=False,
    provider=None,
    scorer=None,
):
    course = subject(course)
    require(1 <= limit <= 50 and mode in MODES, "Invalid mode or limit")
    require(
        sum([bool(query.strip()), bool(qid), bool(related)]) <= 1,
        "Use one of query, exact ID or related ID",
    )
    require(mode != "solution" or solution, "Solution channel requires explicit answer access")
    pool = questions.fetch(db, course)
    seed = pool.get(related)
    require(not related or seed, "Unknown seed in this subject")
    items = {
        i: q
        for i, q in pool.items()
        if (not qid or qid == i)
        and (not year or q["year"] == year)
        and (not kind or q["kind"] == kind)
        and matches(topic, q["topics"])
        and (not seed or (i != related and (not _passage(q) or _passage(q) != _passage(seed))))
    }
    notes = []
    signals: dict[str, dict] = {i: {} for i in items}
    route = "exact"
    state = "off"
    if seed:
        query = seed["stem"][:300] + " " + seed["topics"][0][:180]
    if not query.strip() or not items:
        ranked = list(items)
    else:
        raw = text(query, 512)
        qtext = expand(course, raw)
        weights = dict(COMPUTING if course == "cs" else PUBLIC)
        if not solution:
            weights.pop("solution", None)
        if VISUAL.search(qtext) or mode == "figure":
            weights["figure"] = 0.85
        if mode not in ("hybrid", "rrf"):
            weights = {mode: 1.0}
        if "bm25" in weights:
            for key, value in bm25(qtext, {k: _lex(q) for k, q in items.items()}).items():
                signals[key]["bm25"] = value
        dense_channels = set(weights) - {"bm25"}
        route = mode
        if dense_channels:
            try:
                if not provider and settings.embedder == "off" and not seed:
                    raise UserError("Embeddings disabled")
                vector_map = _vectors(
                    db, settings, "question", raw, dense_channels, provider, related
                )
                for i in items:
                    signals[i].update(vector_map.get(i, {}))
                if not any(any(k in v for k in dense_channels) for v in signals.values()):
                    raise UserError("Index missing for these channels")
                if "combined" in dense_channels and any(
                    "combined" not in entry for entry in signals.values()
                ):
                    if settings.strict:
                        raise UserError("Incomplete vector index")
                    notes.append("partial-index")
            except (OSError, UserError) as exc:
                if settings.strict or mode not in ("hybrid", "rrf"):
                    raise UserError("Requested vector route unavailable") from exc
                route = "bm25"
                notes.append("lexical-only")
        if course == "cs" and seed and mode in ("hybrid", "rrf") and route != "bm25":
            for i, item in items.items():
                common = set(seed["topics"]) & set(item["topics"])
                signals[i]["shared"] = len(common) / len(seed["topics"])
            weights["shared"] = 0.35
        ranked, fusion = fuse(
            signals, weights, 12 if course == "cs" else 40, 40 if course == "cs" else 60
        )
        for i, value in fusion.items():
            signals[i]["rrf"] = value
        if mode == "hybrid" and ranked and (settings.reranker == "onnx" or scorer):
            try:
                fn = scorer or load(settings.rerank_dir).score
                ranked = _neural(qtext, items, ranked, signals, course, fn)
                state = "bge"
            except (OSError, RuntimeError, ValueError, ImportError) as exc:
                if settings.strict:
                    raise UserError("Strict reranker unavailable") from exc
                state = "unavailable"
                notes.append("rerank-fallback")
    chosen = []
    groups = set()
    for key in ranked:
        group = _passage(items[key])
        if distinct and group and group in groups:
            continue
        if group:
            groups.add(group)
        item = questions.view(items[key], solution=solution, topics=with_topics)
        if explain:
            item["scores"] = signals[key]
        if with_topics:
            item["evidence"] = [
                {k: v for k, v in r.items() if k != "body"}
                for r in documents.outline(db, course, items[key]["topics"][0])
            ]
        chosen.append(item)
        if len(chosen) == limit:
            break
    return dict(route=route, reranker=state, notices=notes, items=chosen)


def search_documents(
    db,
    settings,
    query,
    *,
    course=None,
    key=None,
    revision=None,
    appendix=False,
    limit=5,
    provider=None,
):
    require(1 <= limit <= 50, "Invalid limit")
    query = text(query, 512)
    rows = documents.sections(db, course, key, revision, appendix)
    chosen: dict[str, dict] = {}
    for r in rows:
        chosen.setdefault(chunk_ref(r), r)
    signals = {
        k: {"bm25": v}
        for k, v in bm25(
            query, {k: r["heading"] + "\n" + r["body"] for k, r in chosen.items()}
        ).items()
    }
    route = "bm25"
    if (provider or settings.embedder != "off") and chosen:
        try:
            channels = _vectors(db, settings, "chunk", query, {"body"}, provider)
            if settings.strict:
                require(
                    all(ref in channels for ref in chosen),
                    "Run index before strict document search",
                )
            for ref in chosen:
                if ref in channels:
                    signals[ref].update(channels[ref])
                    route = "hybrid"
        except (UserError, OSError):
            if settings.strict:
                raise
    order, _ = fuse(signals, {"bm25": 1, "body": 1}, 60, 50)
    return dict(route=route, items=[chosen[k] for k in order[:limit]])
