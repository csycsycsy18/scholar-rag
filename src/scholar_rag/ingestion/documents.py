"""Versioned content-addressed learning documents and explicit syllabus bindings."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from ..common import fingerprint, plain_file, sha, text
from ..config import require
from ..subjects import ancestors, subject
from .pdf import pages

EXTENSIONS = {".pdf", ".txt", ".md", ".markdown"}


@dataclass(frozen=True)
class Source:
    key: str
    subject: str
    filename: str
    media: str
    raw: bytes
    chunks: tuple

    @property
    def digest(self):
        return sha(self.raw)


def _chunks(parts: list[str], pdf: bool, appendix_from: int | None):
    """Retain line ranges and page boundaries. Appendix markers are monotonic."""
    section = "body"
    line = 0
    if appendix_from is not None:
        require(pdf and 1 <= appendix_from <= len(parts), "Appendix cutoff must be a PDF page")
    for page, part in enumerate(parts, 1):
        title = ""
        start = line + 1
        buf = ""
        if page == appendix_from:
            section = "appendix"
        for s in part.splitlines(keepends=True):
            require(len(s) <= 3000, "Split long lines before ingesting")
            heading = re.match(r"^(#{1,6})\s+(.+)", s)
            if buf and (heading or len(buf) + len(s) > 1300):
                yield (section, page if pdf else None, start, line, title, buf)
                start = line + 1
                buf = ""
            if heading:
                title = heading[2].strip()
                if re.match(r"^(?:附录|appendix\b)", title, re.I):
                    section = "appendix"
            buf += s
            line += 1
        if buf:
            yield (section, page if pdf else None, start, line, title, buf)


def parse(
    raw: bytes, filename: str, course: str, key=None, *, appendix_from=None, ocr=None
) -> Source:
    suffix = Path(filename).suffix.lower()
    require(
        suffix in EXTENSIONS and 0 < len(raw) <= 20_000_000, "Unsupported or oversized document"
    )
    name = text(unicodedata.normalize("NFC", key or filename).casefold(), 300)
    require(not any(ord(c) < 32 for c in name), "Invalid document key")
    pdf = suffix == ".pdf"
    parts = pages(raw, ocr) if pdf else [raw.decode("utf-8-sig")]
    require(
        all(p.strip() and "\0" not in p for p in parts)
        and sum(len(p.encode()) for p in parts) <= 2_000_000,
        "Empty or oversized extracted text",
    )
    chunks = tuple(_chunks(parts, pdf, appendix_from))
    require(
        len(chunks) <= 3000 and "".join(c[-1] for c in chunks) == "".join(parts),
        "Source coverage check failed",
    )
    return Source(name, subject(course), filename, "pdf" if pdf else "text", raw, chunks)


def collect(path: Path, course: str, key=None, *, appendix_from=None, ocr=None) -> list[Source]:
    require(not path.is_symlink() and not path.is_junction(), "Choose a regular file or directory")
    if path.is_file():
        return [
            parse(
                plain_file(path, 20_000_000),
                path.name,
                course,
                key,
                appendix_from=appendix_from,
                ocr=ocr,
            )
        ]
    require(path.is_dir() and not appendix_from, "Invalid directory or cutoff")
    out: list[Source] = []
    size = 0
    for p in sorted(path.rglob("*")):
        if p.suffix.lower() not in EXTENSIONS or not p.is_file():
            continue
        rel = p.relative_to(path)
        if any(x.startswith(".") for x in rel.parts):
            continue
        require(
            not any(f.is_symlink() or f.is_junction() for f in (p, *p.parents)),
            "Symlinked inputs are not accepted",
        )
        size += p.stat().st_size
        require(len(out) < 50 and size <= 25_000_000, "Select a smaller batch")
        out.append(
            parse(
                plain_file(p, 20_000_000),
                p.name,
                course,
                (key.rstrip("/") + "/" if key else "") + rel.as_posix(),
                ocr=ocr,
            )
        )
    require(out, "No suitable inputs")
    return out


def head(db, key):
    return db.one(
        """SELECT h.revision,h.generation,r.subject,r.digest FROM heads h
      JOIN revisions r USING(doc_key,revision) WHERE h.doc_key=?""",
        (key,),
    )


def preview(db, sources):
    require(sources and len(set(s.key for s in sources)) == len(sources), "Duplicate logical keys")
    plans = []
    seen: dict[str, str] = {}
    for s in sources:
        h = head(db, s.key)
        require(not h or s.subject == h["subject"], "Subject mismatch for this document")
        rev = db.one(
            "SELECT revision FROM revisions WHERE doc_key=? AND digest=?", (s.key, s.digest)
        )
        stored = db.one("SELECT media FROM sources WHERE digest=?", (s.digest,))
        layout = fingerprint([s.media, s.chunks])
        if stored:
            chunks = db.all(
                "SELECT section,page,first_line,last_line,heading,body FROM chunks WHERE digest=? ORDER BY seq",
                (s.digest,),
            )
            require(
                fingerprint([stored["media"], [list(c.values()) for c in chunks]]) == layout,
                "Existing source uses different extraction or appendix boundaries",
            )
        if s.digest in seen:
            require(seen[s.digest] == layout, "Conflicting parse results")
        if rev:
            state = "unchanged" if h and h["revision"] == rev["revision"] else "historical"
        elif stored or s.digest in seen:
            state = "alias"
        else:
            state = "revision" if h else "new"
        seen[s.digest] = layout
        plans.append(
            dict(
                key=s.key,
                subject=s.subject,
                filename=s.filename,
                digest=s.digest,
                layout=layout,
                chunks=len(s.chunks),
                state=state,
                base=h,
            )
        )
    return {"token": fingerprint(plans), "documents": plans}


def _point(db, key, h, rev, action):
    gen = (h["generation"] if h else 0) + 1
    db.execute("INSERT INTO version_events VALUES(?,?,?,?)", (key, gen, rev, action))
    db.execute(
        """INSERT INTO heads VALUES(?,?,?) ON CONFLICT(doc_key) DO UPDATE SET
                generation=excluded.generation, revision=excluded.revision""",
        (key, gen, rev),
    )


def apply(db, sources, token):
    plan = preview(db, sources)
    require(token == plan["token"], "Stale or missing preview. Preview again.")
    for s, step in zip(sources, plan["documents"], strict=True):
        if step["state"] in ("unchanged", "historical"):
            continue
        if step["state"] != "alias":
            db.execute("INSERT INTO sources VALUES(?,?,?)", (s.digest, s.raw, s.media))
            db.many(
                "INSERT INTO chunks VALUES(?,?,?,?,?,?,?,?)",
                [(s.digest, i, *c) for i, c in enumerate(s.chunks, 1)],
            )
        require(
            sha(bytes(db.scalar("SELECT raw FROM sources WHERE digest=?", (s.digest,))))
            == s.digest,
            "Source integrity failure",
        )
        rev = db.scalar(
            "SELECT coalesce(max(revision),0)+1 FROM revisions WHERE doc_key=?", (s.key,)
        )
        db.execute(
            "INSERT INTO revisions VALUES(?,?,?,?,?)", (s.key, rev, s.subject, s.filename, s.digest)
        )
        _point(db, s.key, step["base"], rev, "import")
    return {
        "current": {s.key: head(db, s.key) for s in sources},
        "states": [p["state"] for p in plan["documents"]],
    }


def activate(db, key, revision, generation):
    h = head(db, key)
    require(h and h["generation"] == generation, "Stale generation or unknown document")
    require(
        db.one("SELECT revision FROM revisions WHERE doc_key=? AND revision=?", (key, revision)),
        "Unknown revision",
    )
    if h["revision"] != revision:
        _point(db, key, h, revision, "activate")
    return head(db, key)


def history(db, key):
    return {
        "current": head(db, key),
        "versions": db.all("SELECT * FROM revisions WHERE doc_key=? ORDER BY revision", (key,)),
        "events": db.all(
            "SELECT * FROM version_events WHERE doc_key=? ORDER BY generation", (key,)
        ),
    }


def diff(db, key, left, right):
    from difflib import unified_diff

    def lines(rev):
        values = db.all(
            """SELECT body FROM revisions JOIN chunks USING(digest)
                  WHERE doc_key=? AND revision=? ORDER BY seq""",
            (key, rev),
        )
        require(values, "Unknown revision")
        return [line for row in values for line in row["body"].splitlines()]

    return list(unified_diff(lines(left), lines(right), str(left), str(right), lineterm=""))


def sections(db, course=None, key=None, revision=None, appendix=False):
    require(revision is None or key, "Historical search requires a key")
    extra = "h.revision=r.revision" if revision is None else "r.revision=?"
    params = [] if revision is None else [revision]
    if course:
        extra += " AND r.subject=?"
        params.append(subject(course))
    if key:
        extra += " AND r.doc_key=?"
        params.append(key)
    return db.all(
        """SELECT r.doc_key,r.revision,r.subject,r.filename,c.* FROM revisions r
        JOIN heads h USING(doc_key) JOIN chunks c USING(digest)
        WHERE c.section=? AND """
        + extra
        + " ORDER BY r.doc_key,c.seq",
        ["appendix" if appendix else "body", *params],
    )


def bind(db, course, path, key, digest, seq):
    h = head(db, key)
    course = subject(course)
    require(
        h and h["digest"] == digest and h["subject"] == course, "Wrong subject or outdated content"
    )
    require(
        db.one("SELECT 1 FROM topics WHERE subject=? AND path=?", (course, path)), "Unknown topic"
    )
    row = db.one("SELECT section FROM chunks WHERE digest=? AND seq=?", (digest, seq))
    require(row and row["section"] == "body", "Only main text can be linked")
    db.execute(
        "INSERT INTO outline_links VALUES(?,?,?,?,?,?) ON CONFLICT DO NOTHING",
        (course, path, key, h["revision"], digest, seq),
    )
    return {"path": path, "revision": h["revision"], "seq": seq}


def outline(db, course, path):
    labels = ancestors(path)
    rows = db.all(
        """SELECT l.path,l.doc_key,l.revision,l.seq,l.digest,c.page,c.first_line,c.last_line,c.heading,c.body
        FROM outline_links l JOIN heads h USING(doc_key,revision) JOIN chunks c USING(digest,seq)
        WHERE l.subject=? AND c.section='body' ORDER BY l.path,l.doc_key,l.seq""",
        (subject(course),),
    )
    matches = [dict(r, direct=r["path"] == path) for r in rows if r["path"] in labels]
    return sorted(matches, key=lambda r: not r["direct"])
