"""Reproducible evaluation on bundled synthetic content only. Never access a user's database."""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import tempfile
from pathlib import Path

from scholar_rag.common import fingerprint, sha
from scholar_rag.config import Settings, require
from scholar_rag.database import connect
from scholar_rag.demo import RESOURCES, setup
from scholar_rag.embedding.index import build
from scholar_rag.embedding.ollama import Ollama
from scholar_rag.ingestion.questions import fetch
from scholar_rag.retrieval.hybrid import search

DATA = Path(__file__).parent / "datasets/synthetic.jsonl"


def metrics(ranked, gold):
    hits = [i for i, item in enumerate(ranked[:20], 1) if item in gold]
    ideal = sum(1 / math.log2(i + 2) for i in range(min(len(gold), 5)))
    return {
        "hit@1": int(1 in hits),
        "hit@3": int(any(i <= 3 for i in hits)),
        "hit@5": int(any(i <= 5 for i in hits)),
        "recall@5": sum(i <= 5 for i in hits) / len(gold),
        "mrr@20": 1 / hits[0] if hits else 0,
        "ndcg@5": sum(1 / math.log2(i + 1) for i in hits if i <= 5) / ideal,
    }


class Memo:
    def __init__(self, model):
        self.model = model
        self.cache = {}

    def encode(self, texts):
        k = tuple(texts)
        if k not in self.cache:
            self.cache[k] = self.model.encode(texts)
        return self.cache[k]


def run(settings, neural=False):
    cases = [json.loads(line) for line in DATA.read_text(encoding="utf8").splitlines()]
    info = setup(settings)
    modes = ["bm25"]
    if neural:
        index = build(settings, apply=True)
        modes += ["combined", "rrf", "hybrid"]
        info.update(
            model=settings.model,
            dimensions=settings.dimensions,
            representations=index["representations"],
            encoded=index["to_encode"],
        )
    memo = Memo(Ollama(settings))
    results = []
    with connect(settings) as db:
        pool = fetch(db)
        for case in cases:
            require(
                case["targets"]
                and all(pool[q]["subject"] == case["subject"] for q in case["targets"]),
                "Invalid labels",
            )
            rankings = {}
            for mode in modes:
                out = search(
                    db,
                    settings,
                    case["subject"],
                    case["query"],
                    mode=mode,
                    limit=20,
                    provider=memo if neural else None,
                )
                require(not out["notices"] and out["route"] == mode, "Unexpected degraded route")
                if mode == "hybrid":
                    require(out["reranker"] == "bge", "Missing neural scores")
                rankings[mode] = [x["qid"] for x in out["items"]]
            results.append(dict(**case, rankings=rankings))
    totals = {}
    for mode in modes:
        rows = [metrics(r["rankings"][mode], r["targets"]) for r in results]
        totals[mode] = {k: round(statistics.mean(r[k] for r in rows), 6) for k in rows[0]}
    return {
        "dataset": info,
        "queries": len(cases),
        "cases_sha256": sha(DATA.read_bytes()),
        "corpus_sha256": fingerprint(
            [
                json.loads(line)
                for line in (RESOURCES / "questions.jsonl").read_text(encoding="utf8").splitlines()
            ]
        ),
        "scores": totals,
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--neural", action="store_true", help="Use loopback Ollama and verified BGE weights"
    )
    parser.add_argument(
        "--output", type=Path, help="Create a new JSON report without overwriting a previous run"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="scholar-eval-") as tmp:
        conf = Settings(Path(tmp), strict=True)
        if args.neural:
            conf = Settings(
                Path(tmp),
                embedder="ollama",
                reranker="onnx",
                strict=True,
                rerank_dir=Path(os.environ["SCHOLAR_RERANK_DIR"]),
            )
        record = run(conf, args.neural)
    if args.output:
        with args.output.open("x", encoding="utf8", newline="\n") as f:
            json.dump(record, f, ensure_ascii=False, indent=2)
            f.write("\n")
    print(json.dumps({k: v for k, v in record.items() if k != "results"}, indent=2))
