"""Inspect a change plan, then apply it to a disposable demo profile."""

from pathlib import Path
from tempfile import TemporaryDirectory

from scholar_rag.config import Settings
from scholar_rag.database import connect
from scholar_rag.ingestion import documents

with TemporaryDirectory() as tmp:
    cfg = Settings(Path(tmp))
    src = documents.parse(b"# Definitions\nA draft.\n", "guide.md", "english")
    with connect(cfg, initialize=True) as db:
        token = documents.preview(db, [src])["token"]
        print(documents.apply(db, [src], token))
        print(documents.history(db, src.key))
