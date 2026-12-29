import os
from uuid import uuid4
import pytest
from pg_store import Collection, scope


def test_scope():
    for bad in (None, {}, {"source": "B"}, {"owner": ""}):
        with pytest.raises(ValueError):
            scope(bad)


@pytest.mark.skipif(
    not os.getenv("DOCMIND_TEST_DSN"), reason="Requires disposable pgvector"
)
def test_postgres():
    import psycopg

    dsn = os.environ["DOCMIND_TEST_DSN"]
    with psycopg.connect(dsn) as db:
        db.execute("CREATE EXTENSION IF NOT EXISTS vector")
    store = Collection(dsn)
    a, b = uuid4().hex, uuid4().hex
    ids = [uuid4().hex for _ in range(3)]
    rows = [dict(owner=o, source=s, page=1) for o, s in ((a, "X"), (a, "Y"), (b, "X"))]
    store.add(ids, ["one", "two", "secret"], rows, [[1, 0], [0, 1], [1, 0]])
    where = {"$and": [{"owner": a}, {"source": "X"}]}
    assert store.get(where=where, include=[])["ids"] == ids[:1]
    hits = store.query([[1, 0]], 3, {"owner": a})
    assert hits["documents"] == [["one", "two"]]
    assert hits["distances"][0] == pytest.approx([0, 2])
    assert store.get(where=where, include=["embeddings"])["embeddings"] == [[1, 0]]
    for row in rows:
        store.delete({"$and": [{"owner": row["owner"]}, {"source": row["source"]}]})
    assert not store.get(where={"owner": a})["ids"]
