"""Smoke-test the installed CLI without writing to a developer's home profile."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    clean = {
        k: v for k, v in os.environ.items() if not k.startswith("SCHOLAR_") and k != "PYTHONPATH"
    }
    with tempfile.TemporaryDirectory(prefix="scholar smoke ") as tmp:
        clean.update(
            SCHOLAR_HOME=str(Path(tmp) / "local store"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"
        )

        def invoke(*args):
            r = subprocess.run(
                [sys.executable, "-B", "-m", "scholar_rag", *args],
                cwd=tmp,
                env=clean,
                capture_output=True,
                timeout=30,
                check=True,
            )
            return json.loads(r.stdout)

        assert invoke("doctor")["profile"] == "demo"
        assert invoke("demo")["added"] == 48
        assert invoke("demo")["added"] == 0
        assert invoke("status")["counts"]["heads"] == 4
        assert invoke("search", "GBN", "--subject", "cs")["items"][0]["qid"] == "cs-2024-005"
        assert (
            invoke("docs", "search", "二重积分", "--subject", "math")["items"][0]["section"]
            == "body"
        )
        assert (
            invoke("quiz", "preview", "--subject", "english", "--group", "2024/Text1")["total"] == 2
        )
        assert invoke("status")["counts"]["quizzes"] == 0
        print(
            "PASS: isolated install, 48 questions, 4 documents, lexical search, passage preview, no saved quiz."
        )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization")
    main()
