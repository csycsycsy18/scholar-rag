"""Generate a self-contained, synthetic text PDF without any user documents."""

import pytest

from scholar_rag.config import Settings, UserError
from scholar_rag.database import connect
from scholar_rag.ingestion import documents, questions
from scholar_rag.ingestion.splitter import draft

pytest.importorskip("pypdfium2")
pytest.importorskip("PIL")


def paper(lines):
    body = b"BT /F1 14 Tf 20 245 Td "
    for line in lines:
        body += b"(" + line.encode("ascii") + b") Tj 0 -28 Td "
    body += b"ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 300] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(body) + body + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    table = b"0000000000 65535 f \n"
    for i, obj in enumerate(objects, 1):
        table += b"%010d 00000 n \n" % len(out)
        out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    return (
        out
        + b"xref\n0 6\n"
        + table
        + b"trailer << /Root 1 0 R /Size 6 >>\nstartxref\n%d\n" % len(out)
        + b"%%EOF\n"
    )


def test_split_and_crop(tmp_path):
    from PIL import Image

    raw = paper(["1. First question?", "A. Alpha", "B. Beta", "2. Explain your work."])
    keys = paper(["1. B", "2. Possible reasoning."])
    docs = documents.parse(raw, "sheet.pdf", "cs")
    rows = draft(raw, "cs", 2025, 2, "generated", keys)
    assert rows[0]["question"]["answer"] == "B"
    q = rows[0]["question"]
    q["topics"] = ["Test"]
    q["regions"] = [dict(digest=docs.digest, role="question", page=1, box=[0, 0, 1, 0.43])]
    with connect(Settings(tmp_path), initialize=True) as db:
        documents.apply(db, [docs], documents.preview(db, [docs])["token"])
        questions.publish(db, [q], questions.plan(db, [q])[1]["token"])
        data = questions.view(questions.fetch(db)["cs-2025-001"])
        assert "answer" not in data
        selected = questions.render(db, [data], tmp_path / "out")
        with Image.open(selected[0]["images"][0]) as image:
            low, high = image.convert("L").getextrema()
            assert high - low > 100
    with pytest.raises(UserError):
        documents.parse(paper([]), "blank.pdf", "cs")
