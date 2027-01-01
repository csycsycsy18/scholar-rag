import json
import runpy
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]


def test_published_scores():
    code = runpy.run_path(str(ROOT / "benchmarks/evaluate.py"))
    report = json.loads((ROOT / "benchmarks/reports/synthetic-v1.json").read_text(encoding="utf-8"))
    assert len(report["results"]) == report["queries"] == 32
    for mode, expected in report["scores"].items():
        rows = [
            code["metrics"](item["rankings"][mode], item["targets"]) for item in report["results"]
        ]
        assert {k: round(mean(r[k] for r in rows), 6) for k in expected} == expected


def test_lexical_replay(tmp_path):
    code = runpy.run_path(str(ROOT / "benchmarks/evaluate.py"))
    measured = code["run"](code["Settings"](tmp_path, strict=True))
    original = json.loads(
        (ROOT / "benchmarks/reports/synthetic-v1.json").read_text(encoding="utf-8")
    )
    for k in ("queries", "corpus_sha256", "cases_sha256"):
        assert measured[k] == original[k]
    assert measured["scores"]["bm25"] == original["scores"]["bm25"]
