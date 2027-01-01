"""Produce drafts only. Verify layout, mappings and answer keys before importing."""

import re

from ..config import require
from .pdf import pages

MARKER = re.compile(r"^\s*(\d{1,3})\s*[.．、](?!\d)\s*(.*)$")
CHOICE = re.compile(r"^\s*[\[（(]?([A-J])(?:[\]）)]|[.．、])\s*(.+)$")


def split_numbered(parts, expected):
    require(1 <= expected <= 500, "Specify expected item count")
    items: list[dict] = []
    for page, part in enumerate(parts, 1):
        for line in part.splitlines():
            mark = MARKER.match(line)
            if mark and int(mark[1]) == len(items) + 1:
                items.append({"number": len(items) + 1, "lines": [mark[2]], "pages": [page]})
            elif items and line.strip():
                items[-1]["lines"].append(line)
                if page != items[-1]["pages"][-1]:
                    items[-1]["pages"].append(page)
    require(len(items) == expected, "Question numbers incomplete; review this layout manually")
    return items


def draft(raw, course, year, count, source, answers=None, ocr=None):
    items = split_numbered(pages(raw, ocr), count)
    solutions = split_numbered(pages(answers, ocr), count) if answers else []
    out = []
    for i, entry in enumerate(items):
        stem = []
        options = {}
        for line in entry["lines"]:
            opt = CHOICE.match(line)
            if opt:
                require(opt[1] not in options, "Ambiguous choice layout")
                options[opt[1]] = opt[2]
            elif options:
                options[next(reversed(options))] += "\n" + line
            else:
                stem.append(line)
        row = {
            "subject": course,
            "year": year,
            "number": i + 1,
            "stem": "\n".join(stem).strip(),
            "kind": "manual",
            "source": source,
            "topics": [],
        }
        if options:
            row.update(kind="single", choices=options)
        if solutions:
            answer = "\n".join(solutions[i]["lines"]).strip()
            row["solution"] = answer
            key = re.match(r"^(?:答案[：:]\s*)?([A-J]+)(?:\s|[.。]|$)", answer)
            if key and options:
                row["answer"] = key[1]
                row["kind"] = "multiple" if len(key[1]) > 1 else "single"
        out.append(
            {
                "question": row,
                "pages": entry["pages"],
                "solution_pages": solutions[i]["pages"] if solutions else [],
            }
        )
    return out
