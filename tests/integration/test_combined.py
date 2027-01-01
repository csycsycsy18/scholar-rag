"""End-to-end test on a fresh, local pgvector instance, with real text encoders."""

import os
import uuid
from pathlib import Path

import pytest

from scholar_rag.config import Settings
from scholar_rag.database import connect
from scholar_rag.demo import setup
from scholar_rag.embedding.index import build
from scholar_rag.learning import quiz
from scholar_rag.learning.analysis import inventory, mastery
from scholar_rag.retrieval.hybrid import search, search_documents
from scholar_rag.tutor import prepare

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.neural,
    pytest.mark.skipif(
        not os.getenv("SCHOLAR_TEST_INSTANCE") or os.getenv("SCHOLAR_TEST_NEURAL") != "1",
        reason="requires disposable test database and explicit model opt-in",
    ),
]


def test_combined(tmp_path):
    s = Settings(
        tmp_path,
        profile="test",
        embedder="ollama",
        reranker="onnx",
        strict=True,
        rerank_dir=Path(os.environ["SCHOLAR_RERANK_DIR"]),
    )
    setup(s)
    report = build(s, apply=True)
    assert report["representations"] == 290
    assert not build(s, apply=True)["to_encode"]
    with connect(s) as db:
        assert (
            db.scalar("SELECT min(public.vector_dims(embedding)) FROM vectors WHERE dims=2560")
            == 2560
        )
        result = search(db, s, "cs", "GBN 发送窗口", limit=3)
        assert result["reranker"] == "bge" and result["route"] == "hybrid"
        assert any(q["number"] == 5 for q in result["items"])
        assert search_documents(db, s, "滑动窗口", course="cs")["items"][0]["heading"].endswith(
            "滑动窗口"
        )
        ctx = prepare(db, "cs", "计算机网络/滑动窗口", count=1)
        assert ctx["evidence"] and ctx["preview"] and ctx["examples"]
        baseline = db.scalar("SELECT count(*) FROM quizzes")
    uid = str(uuid.uuid4())
    with connect(s, write=True, rollback=True) as db:
        quiz.plan(db, "408", uid, start=True, ids=["cs-2024-005"])
        quiz.record(db, "408", uid, "submit", [dict(slot=1, answer="A")])
        assert mastery(inventory(db, "cs"))["计算机网络/滑动窗口"]["active"] == 1
        assert quiz.plan(db, "cs", mode="weak")["items"][0]["qid"] == "cs-2024-006"
    with connect(s) as db:
        assert db.scalar("SELECT count(*) FROM quizzes") == baseline
