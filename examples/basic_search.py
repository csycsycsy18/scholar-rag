"""Run with an installed package, e.g. uv run python examples/basic_search.py."""

from pathlib import Path
from tempfile import TemporaryDirectory

from scholar_rag.config import Settings
from scholar_rag.database import connect
from scholar_rag.demo import setup
from scholar_rag.retrieval.hybrid import search

with TemporaryDirectory() as tmp:
    cfg = Settings(Path(tmp))
    setup(cfg)
    with connect(cfg) as db:
        result = search(db, cfg, "cs", "GBN", mode="bm25")
        for question in result["items"]:
            print(question["qid"], question["stem"])
