import runpy
from pathlib import Path

module = runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/privacy.py"))
problems = module["problems"]


def test_allowlist_and_data():
    assert problems(".env", b"anything")
    assert problems("src/scholar_rag/resources/private.jsonl", b"[]")
    assert problems("scripts/run.py", b"a\x00b")
    assert problems("docs/database.md", ("https://notion." + "so/" + "f" * 32).encode())
    assert problems("README.md", ("C:" + "/Users/" + "someone/notes").encode())
    assert problems(".env.example", b"SCHOLAR_TEST_PASSWORD=" + b"filled")
    assert not problems("README.md", b"Offline retrieval example")
