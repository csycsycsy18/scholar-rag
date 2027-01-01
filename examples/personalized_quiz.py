"""The example uses fictional answers in a fresh, temporary store."""

from pathlib import Path
from tempfile import TemporaryDirectory

from scholar_rag.config import Settings
from scholar_rag.database import connect
from scholar_rag.demo import setup
from scholar_rag.learning import quiz
from scholar_rag.learning.analysis import inventory, mistakes

with TemporaryDirectory() as tmp:
    cfg = Settings(Path(tmp))
    setup(cfg)
    with connect(cfg, write=True, rollback=True) as db:
        selected = ["cs-2024-005"]
        uid = quiz.plan(db, "cs", ids=selected)["id"]
        quiz.plan(db, "cs", uid, ids=selected, start=True)
        quiz.record(db, "cs", uid, "submit", [{"slot": 1, "answer": "A"}])
        print(mistakes(inventory(db, "cs")))
        print(quiz.plan(db, "cs", mode="weak")["items"])
