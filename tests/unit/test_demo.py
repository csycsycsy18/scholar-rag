from scholar_rag.config import Settings
from scholar_rag.database import connect
from scholar_rag.demo import setup
from scholar_rag.ingestion.documents import outline, sections
from scholar_rag.ingestion.questions import fetch


def test_demo(tmp_path):
    s = Settings(tmp_path)
    one = setup(s)
    assert one["questions"] == one["added"] == 48
    assert setup(s)["added"] == 0
    with connect(s) as db:
        for q in fetch(db).values():
            assert all(outline(db, q["subject"], t)[0]["direct"] for t in q["topics"])
        assert len(sections(db, appendix=True)) == 1
        assert len(sections(db)) == 40
