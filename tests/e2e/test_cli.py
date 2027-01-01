"""Exercise the installed package from a different working directory with no user data."""

import json
import os
import subprocess
import sys
import uuid

import pytest


@pytest.fixture
def cli(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("SCHOLAR_")}
    env.update(
        SCHOLAR_HOME=str(tmp_path / "isolated store"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"
    )

    def run(*args, stdin=None, error=False):
        p = subprocess.run(
            [sys.executable, "-m", "scholar_rag", *args],
            env=env,
            cwd=tmp_path,
            input=json.dumps(stdin).encode() if stdin is not None else b"",
            capture_output=True,
            timeout=20,
        )
        assert p.returncode == (2 if error else 0), p.stderr.decode("utf8", "replace")[:200]
        if error:
            return p.stderr.decode("utf8")
        return json.loads(p.stdout)

    return run


def test_demo_cli(cli):
    assert cli("doctor")["network_checked"] is False
    cli("overview", error=True)
    assert cli("demo")["added"] == 48
    assert cli("demo")["added"] == 0
    assert cli("status")["counts"]["attempts"] == 0
    assert cli("docs", "search", "二重积分", "--subject", "数学二")["items"][0]["section"] == "body"
    assert cli("docs", "search", "预测", "--appendix")["items"][0]["section"] == "appendix"
    assert cli("topics", "--subject", "408", "--topic", "窗口")
    assert cli("prepare", "--subject", "english", "--topic", "阅读")["recorded"] is False
    assert cli("search", "滑动窗口", "--subject", "cs")["items"][0]["qid"] in {
        "cs-2024-005",
        "cs-2024-006",
    }
    cli("--strict", "search", "vector", "--subject", "cs", error=True)
    assert cli("index")["to_encode"] > 48


def test_quiz_cli(cli):
    cli("demo")
    opts = ["--subject", "math", "--ids", "math-2024-001", "math-2024-006"]
    preview = cli("quiz", "preview", *opts)
    assert not preview["recorded"]
    session = ["--subject", "math", "--id", preview["id"]]
    assert cli("quiz", "start", *opts, "--id", preview["id"])["items"] == preview["items"]
    assert (
        cli(
            "quiz",
            "submit",
            *session,
            stdin=[{"slot": 1, "answer": "A"}, {"slot": 2, "answer": "x in [0,2]"}],
        )["results"][1]["state"]
        == "pending"
    )
    assert len(cli("mistakes", "--subject", "math")) == 1
    assert cli("quiz", "review", *session)["pending"] == 1
    cli("quiz", "grade", *session, stdin=[{"slot": 2, "earned": 3, "steps": {"range": 3}}])
    assert cli("quiz", "close", *session)["closed"]
    assert cli("overview")["math"]["attempts"] == 2
    assert cli("mastery", "--subject", "math")
    cli(
        "progress", "learned", "--topic", "高等数学", "--id", str(uuid.uuid4()), "--subject", "math"
    )
    assert cli("schedule", "--subject", "math")
    assert cli("history", "--subject", "math")[0]["graded"] == 2


def test_preview_conflict(cli, tmp_path):
    assert cli("init")["initialized"]
    file = tmp_path / "demo file.md"
    file.write_text("# One\nalpha", encoding="utf8")
    args = ["ingest", str(file), "--subject", "cs", "--key", "network"]
    token = cli(*args)["token"]
    file.write_text("# One\nbeta", encoding="utf8")
    cli(*args, "--apply", "--expect", token, error=True)
    assert cli("status")["counts"]["heads"] == 0
    cli(*args, "--apply", "--expect", cli(*args)["token"])
    assert cli("docs", "history", "--key", "network")["current"]["revision"] == 1
    path = tmp_path / "question.jsonl"
    path.write_text(
        json.dumps(
            dict(
                subject="cs",
                year=2024,
                number=1,
                kind="manual",
                topics=["Intro"],
                stem="Why?",
                source="test",
            )
        ),
        encoding="utf8",
    )
    token = cli("import-questions", str(path))["token"]
    assert cli("import-questions", str(path), "--apply", "--expect", token)["new"] == 1
