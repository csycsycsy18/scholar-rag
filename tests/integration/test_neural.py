"""Explicit opt-in. Only the project's synthetic corpus is passed to local inference."""

import os
from pathlib import Path

import pytest

from scholar_rag.config import Settings
from scholar_rag.database import connect
from scholar_rag.demo import setup
from scholar_rag.embedding.index import build
from scholar_rag.retrieval.hybrid import search, search_documents

pytestmark = [
    pytest.mark.neural,
    pytest.mark.skipif(os.getenv("SCHOLAR_TEST_NEURAL") != "1", reason="local models not enabled"),
]


def test_local_neural(tmp_path):
    s = Settings(
        tmp_path,
        embedder="ollama",
        reranker="onnx",
        strict=True,
        rerank_dir=Path(os.environ["SCHOLAR_RERANK_DIR"]),
    )
    setup(s)
    report = build(s, apply=True)
    assert report["to_encode"] > 0 and report["representations"] > 4 * 48
    assert build(s, apply=True)["to_encode"] == 0
    with connect(s) as db:
        for course, query, target in [
            ("cs", "回退N帧的序号空间与滑动窗口", 5),
            ("math", "二次型配方消去交叉项", 10),
            ("english", "library workshops commuters", 1),
            ("politics", "剩余劳动时间", 6),
        ]:
            result = search(db, s, course, query, explain=True)
            assert result["reranker"] == "bge" and not result["notices"]
            assert any(q["number"] == target for q in result["items"][:3])
            assert all("bge" in q["scores"] and "stem" in q["scores"] for q in result["items"])
        docs = search_documents(db, s, "二重积分交换次序", course="math")
        assert docs["route"] == "hybrid"
        assert any("换序" in d["heading"] for d in docs["items"][:3])
