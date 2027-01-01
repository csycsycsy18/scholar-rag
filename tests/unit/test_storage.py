from pathlib import Path

import pytest

from scholar_rag.config import Settings, UserError
from scholar_rag.database import connect


def test_init_and_rollback(tmp_path):
    settings = Settings(home=tmp_path / "scratch")
    with pytest.raises(UserError), connect(settings):
        pass
    assert not settings.db_path.exists()
    for _ in range(2):
        with connect(settings, initialize=True) as db:
            assert db.scalar("SELECT count(*) FROM schema_revisions") == 5
    with connect(settings, write=True, rollback=True) as db:
        db.execute("INSERT INTO topics VALUES(?,?)", ("cs", "demo"))
    with connect(settings) as db:
        assert not db.scalar("SELECT count(*) FROM topics")
    with pytest.raises(UserError), connect(settings) as db:
        db.execute("INSERT INTO topics VALUES(?,?)", ("cs", "bad"))


def test_wrong_schema_and_profile(tmp_path):
    import sqlite3

    settings = Settings(tmp_path)
    raw = sqlite3.connect(settings.db_path)
    raw.execute("CREATE TABLE other(id INT)")
    raw.close()
    with pytest.raises(UserError), connect(settings, initialize=True):
        pass
    with pytest.raises(UserError):
        Settings(Path("."), profile="production")
    with pytest.raises(UserError):
        Settings(Path("."), ollama_url="https://example.org")
