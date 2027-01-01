"""User-facing interface. All reading commands use read-only transactions."""

from __future__ import annotations

import argparse
import json
import sys
from importlib.util import find_spec
from pathlib import Path

from . import __version__, demo, tutor
from .common import dump, plain_file
from .config import PROFILES, Settings, UserError, require
from .database import connect
from .embedding.index import build, plan
from .ingestion import documents as docs
from .ingestion import questions as bank
from .ingestion.splitter import draft
from .integrations.notion import digest_note
from .integrations.notion import draft as note_draft
from .learning import quiz
from .learning.analysis import inventory, mastery, mistakes, overview, schedule
from .retrieval.hybrid import MODES, search, search_documents
from .subjects import SUBJECTS, subject


def parser():
    root = argparse.ArgumentParser(
        prog="scholar-rag", description="Local study corpus, retrieval and adaptive quizzes"
    )
    root.add_argument("--version", action="version", version=__version__)
    root.add_argument("--config", type=Path, help="Explicit TOML profile")
    root.add_argument(
        "--profile",
        choices=list(PROFILES),
        help="demo is local SQLite; dev/test are loopback PostgreSQL",
    )
    root.add_argument(
        "--strict", action="store_true", help="Fail instead of silently changing model paths"
    )
    root.add_argument("--pretty", action="store_true")
    sub = root.add_subparsers(dest="command", required=True)
    for name, description in (
        ("doctor", "Check configuration without starting services"),
        ("init", "Initialize the selected empty schema or apply pending migrations"),
        ("demo", "Load the original demonstration dataset into an empty profile"),
        ("overview", "Read cross-subject practice totals"),
        ("status", "Read corpus and vector index statistics"),
    ):
        sub.add_parser(name, help=description)
    sub.add_parser("index", help="Preview embedding work").add_argument(
        "--apply", action="store_true"
    )
    for name in ("ingest", "import-questions"):
        p = sub.add_parser(name, help="Preview, then apply a reviewed import with --expect")
        p.add_argument("path", type=Path)
        p.add_argument("--apply", action="store_true")
        p.add_argument("--expect")
        if name == "ingest":
            p.add_argument("--subject", required=True)
            p.add_argument("--key")
            p.add_argument("--appendix-from", type=int)
            p.add_argument("--ocr", metavar="LANG")
    p = sub.add_parser("split", help="Draft sequential PDF items; review the results before import")
    p.add_argument("path", type=Path)
    p.add_argument("--answers", type=Path)
    p.add_argument("--subject", required=True)
    p.add_argument("--count", required=True, type=int)
    p.add_argument("--year", required=True, type=int)
    p.add_argument("--ocr", metavar="LANG")
    p = sub.add_parser("docs", help="Current or historical document evidence")
    ds = p.add_subparsers(dest="action", required=True)
    for name in ("search", "history", "diff", "activate", "bind"):
        a = ds.add_parser(name)
        a.add_argument("--key", required=name != "search")
        if name == "search":
            a.add_argument("query")
            a.add_argument("--subject")
            a.add_argument("--revision", type=int)
            a.add_argument(
                "--appendix", action="store_true", help="Appendix only; excluded by default"
            )
            a.add_argument("--limit", type=int, default=5)
        elif name == "diff":
            a.add_argument("versions", type=int, nargs=2)
        elif name == "activate":
            a.add_argument("--revision", type=int, required=True)
            a.add_argument("--generation", type=int, required=True)
            a.add_argument("--apply", action="store_true", required=True)
        elif name == "bind":
            a.add_argument("--subject", required=True)
            a.add_argument("--topic", required=True)
            a.add_argument("--digest", required=True)
            a.add_argument("--seq", required=True, type=int)
            a.add_argument("--apply", action="store_true", required=True)
    for name in (
        "search",
        "topics",
        "prepare",
        "mastery",
        "mistakes",
        "history",
        "schedule",
        "progress",
        "note-draft",
    ):
        a = sub.add_parser(name)
        a.add_argument("--subject", required=True)
        if name in ("search", "topics", "prepare", "progress"):
            a.add_argument("--topic", required=name == "progress")
        if name == "search":
            a.add_argument("query", nargs="?", default="")
            a.add_argument("--mode", choices=MODES, default="hybrid")
            a.add_argument("--qid")
            a.add_argument("--related")
            a.add_argument("--year", type=int)
            a.add_argument("--kind", choices=["single", "multiple", "manual", "boolean"])
            a.add_argument("--limit", type=int, default=5)
            for flag in ("solution", "with-topics", "distinct", "explain", "images"):
                a.add_argument("--" + flag, action="store_true")
        elif name == "prepare":
            a.add_argument("--id")
            a.add_argument("--count", type=int, default=3)
            a.add_argument(
                "--mode", choices=["new", "review", "weak", "adaptive"], default="adaptive"
            )
        elif name == "progress":
            a.add_argument("event", choices=["learned", "reviewed"])
            a.add_argument("--id", required=True)
        elif name == "note-draft":
            a.add_argument("--completed", action="store_true", required=True)
        elif name == "mistakes":
            a.add_argument("--resolved", action="store_true", help="Include resolved items")
            a.add_argument("--due-only", action="store_true")
        elif name == "history":
            a.add_argument("--limit", type=int, default=20)
    sub.add_parser("note-digest", help="Hash a JSON string from stdin for draft drift protection")
    q = sub.add_parser(
        "quiz", help="Only start records a set. Responses and assessments are JSON via stdin."
    )
    qs = q.add_subparsers(dest="action", required=True)
    for name in ("preview", "start", "resume", "submit", "grade", "reflect", "review", "close"):
        a = qs.add_parser(name)
        a.add_argument("--subject", required=True)
        a.add_argument("--id", required=name != "preview")
        if name in ("preview", "start"):
            a.add_argument("--count", type=int, default=3)
            a.add_argument(
                "--mode", choices=["new", "review", "weak", "adaptive"], default="adaptive"
            )
            a.add_argument("--topic")
            a.add_argument("--kind", choices=["single", "multiple", "manual", "boolean"])
            a.add_argument("--ids", nargs="+")
            a.add_argument("--group", help="Passage ID such as 2024/Text1")
            a.add_argument("--historical", action="store_true")
            a.add_argument("--due-only", action="store_true")
        if name in ("preview", "start", "resume"):
            a.add_argument("--images", action="store_true")
    return root


def stdin_value():
    raw = sys.stdin.buffer.read(256001)
    require(0 < len(raw) <= 256000, "Expected a bounded UTF-8 JSON payload via stdin")
    return json.loads(raw.decode("utf-8-sig"))


def dispatch(args, settings):
    cmd = args.command
    action = getattr(args, "action", "")
    if cmd == "doctor":
        return {
            "version": __version__,
            "profile": settings.profile,
            "embedder": settings.embedder,
            "reranker": settings.reranker,
            "model_dir_configured": bool(settings.rerank_dir),
            "modules": {
                k: bool(find_spec(k))
                for k in ("psycopg", "pypdfium2", "PIL", "onnxruntime", "tokenizers")
            },
            "network_checked": False,
        }
    if cmd == "init":
        with connect(settings, initialize=True) as db:
            return {
                "initialized": True,
                "migrations": db.scalar("SELECT count(*) FROM schema_revisions"),
            }
    if cmd == "demo":
        return demo.setup(settings)
    if cmd == "index":
        return build(settings, apply=args.apply)
    if cmd == "note-digest":
        return {"original_hash": digest_note(stdin_value())}
    if cmd == "note-draft":
        return note_draft(args.subject, stdin_value(), args.completed)
    if cmd == "split":
        return draft(
            plain_file(args.path, 20_000_000),
            subject(args.subject),
            args.year,
            args.count,
            args.path.name,
            plain_file(args.answers, 20_000_000) if args.answers else None,
            args.ocr,
        )
    if cmd in ("ingest", "import-questions"):
        require(
            bool(args.expect) == args.apply, "Apply requires --apply and the preview --expect token"
        )
        if cmd == "ingest":
            sources = docs.collect(
                args.path, args.subject, args.key, appendix_from=args.appendix_from, ocr=args.ocr
            )
            with connect(settings, write=args.apply) as db:
                return (
                    docs.apply(db, sources, args.expect)
                    if args.apply
                    else docs.preview(db, sources)
                )
        raw = plain_file(args.path, 25_000_000).decode("utf-8-sig")
        rows = (
            [json.loads(line) for line in raw.splitlines() if line.strip()]
            if args.path.suffix.lower() == ".jsonl"
            else json.loads(raw)
        )
        with connect(settings, write=args.apply) as db:
            return bank.publish(db, rows, args.expect) if args.apply else bank.plan(db, rows)[1]
    mutate = (
        cmd == "progress"
        or (cmd == "docs" and action in ("activate", "bind"))
        or (cmd == "quiz" and action in ("start", "submit", "grade", "reflect", "close"))
    )
    payload = stdin_value() if cmd == "quiz" and action in ("submit", "grade", "reflect") else None
    s = getattr(args, "subject", None)
    with connect(settings, write=mutate) as db:
        if cmd == "status":
            counts = {
                t: db.scalar("SELECT count(*) FROM " + t)
                for t in (
                    "sources",
                    "chunks",
                    "heads",
                    "questions",
                    "topics",
                    "links",
                    "outline_links",
                    "vectors",
                    "quizzes",
                    "attempts",
                )
            }
            return {"profile": settings.profile, "counts": counts, "index": plan(db, settings)[0]}
        if cmd == "overview":
            return {i: overview(db, i) for i in SUBJECTS}
        if cmd == "docs":
            if action == "history":
                return docs.history(db, args.key)
            if action == "diff":
                return docs.diff(db, args.key, *args.versions)
            if action == "activate":
                return docs.activate(db, args.key, args.revision, args.generation)
            if action == "bind":
                return docs.bind(db, s, args.topic, args.key, args.digest, args.seq)
            return search_documents(
                db,
                settings,
                args.query,
                course=s,
                key=args.key,
                revision=args.revision,
                appendix=args.appendix,
                limit=args.limit,
            )
        if cmd == "topics":
            return tutor.candidates(db, s, args.topic or "")
        if cmd == "prepare":
            return tutor.prepare(db, s, args.topic, uid=args.id, count=args.count, mode=args.mode)
        if cmd == "progress":
            return tutor.event(db, s, args.topic, args.id, args.event)
        if cmd == "schedule":
            return schedule(db, s)
        if cmd == "mastery":
            return list(mastery(inventory(db, s)).values())
        if cmd == "mistakes":
            return mistakes(inventory(db, s), args.resolved, args.due_only)
        if cmd == "history":
            return quiz.history(db, s, args.limit)
        if cmd == "search":
            out = search(
                db,
                settings,
                s,
                args.query,
                mode=args.mode,
                qid=args.qid,
                related=args.related,
                topic=args.topic,
                year=args.year,
                kind=args.kind,
                limit=args.limit,
                solution=args.solution,
                with_topics=args.with_topics,
                distinct=args.distinct,
                explain=args.explain,
            )
        elif cmd == "quiz":
            if action == "review":
                return quiz.review(db, s, args.id)
            if action in ("preview", "start"):
                out = quiz.plan(
                    db,
                    s,
                    args.id,
                    start=action == "start",
                    count=args.count,
                    mode=args.mode,
                    topic=args.topic,
                    kind=args.kind,
                    ids=args.ids,
                    group=args.group,
                    historical=args.historical,
                    due_only=args.due_only,
                )
            elif action == "resume":
                out = quiz.resume(db, s, args.id)
            else:
                return quiz.record(db, s, args.id, action, payload)
        else:
            raise UserError("Unsupported operation")
        if getattr(args, "images", False):
            bank.render(db, out["items"], settings.home / "rendered")
        return out


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        settings = Settings.load(args.config, profile=args.profile, strict=args.strict)
        out = dispatch(args, settings)
        print(
            json.dumps(out, ensure_ascii=False, allow_nan=False, indent=2)
            if args.pretty
            else dump(out)
        )
        return 0
    except UserError as exc:
        print(str(exc), file=sys.stderr)
    except (TypeError, ValueError, KeyError, OSError, OverflowError):
        print(
            "Invalid input, path or response. Check the selected profile and payload.",
            file=sys.stderr,
        )
    return 2
