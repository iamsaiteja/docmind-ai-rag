"""Single-instance vector adapter for DocMind. Only offline backups may scan all owners."""

import json
import psycopg
from psycopg.types.json import Jsonb


def scope(where):
    if isinstance(where, dict) and set(where) == {"owner"} and where["owner"]:
        return "owner=%s", [where["owner"]]
    if isinstance(where, dict) and set(where) == {"$and"}:
        owner, source = where["$and"]
        if (
            set(owner) == {"owner"}
            and set(source) == {"source"}
            and owner["owner"]
            and source["source"]
        ):
            return "owner=%s AND source=%s", [owner["owner"], source["source"]]
    raise ValueError("An account filter is required")


class Collection:
    def __init__(self, dsn):
        self.dsn = dsn
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS docmind_chunks(
                id TEXT PRIMARY KEY,owner TEXT NOT NULL,source TEXT NOT NULL,
                body TEXT NOT NULL,meta JSONB NOT NULL,embedding vector NOT NULL)""")
            db.execute(
                "CREATE INDEX IF NOT EXISTS docmind_scope ON docmind_chunks(owner,source)"
            )

    def connect(self):
        return psycopg.connect(self.dsn, connect_timeout=5)

    def add(self, ids, documents, metadatas, embeddings):
        rows = [
            (
                i,
                m["owner"],
                m["source"],
                d,
                Jsonb(m),
                json.dumps(list(map(float, e)), allow_nan=False),
            )
            for i, d, m, e in zip(ids, documents, metadatas, embeddings, strict=True)
        ]
        with self.connect() as db:
            db.cursor().executemany(
                "INSERT INTO docmind_chunks VALUES(%s,%s,%s,%s,%s,%s::vector)", rows
            )

    def count(self):
        with self.connect() as db:
            return db.execute("SELECT count(*) FROM docmind_chunks").fetchone()[0]

    def get(
        self, *, where=None, include=("documents", "metadatas"), limit=None, offset=0
    ):
        if (
            where is None
            and limit == 128
            and set(include) == {"documents", "metadatas", "embeddings"}
        ):
            clause, args = "TRUE", []
        else:
            clause, args = scope(where)
        columns = {
            "ids": "id",
            "documents": "body",
            "metadatas": "meta",
            "embeddings": "embedding::text",
        }
        keys = ["ids", *include]
        fields = ",".join(columns[k] for k in keys)
        with self.connect() as db:
            rows = db.execute(
                f"SELECT {fields} FROM docmind_chunks WHERE {clause} ORDER BY id LIMIT %s OFFSET %s",
                [*args, limit, offset],
            ).fetchall()
        return {
            k: [json.loads(row[i]) if k == "embeddings" else row[i] for row in rows]
            for i, k in enumerate(keys)
        }

    def delete(self, where):
        clause, args = scope(where)
        if len(args) != 2:
            raise ValueError("Select one document")
        with self.connect() as db:
            db.execute(f"DELETE FROM docmind_chunks WHERE {clause}", args)

    def query(self, query_embeddings, n_results, where):
        clause, args = scope(where)
        vector = json.dumps(list(map(float, query_embeddings[0])), allow_nan=False)
        with self.connect() as db:
            rows = db.execute(
                f"""SELECT body,meta,embedding <-> %s::vector AS distance
                FROM docmind_chunks WHERE {clause} ORDER BY distance,id LIMIT %s""",
                [vector, *args, n_results],
            ).fetchall()
        return dict(
            documents=[[r[0] for r in rows]],
            metadatas=[[r[1] for r in rows]],
            distances=[[r[2] ** 2 for r in rows]],
        )


def import_snapshot(path, store):
    """Run offline against an empty target and a trusted DocMind snapshot."""
    import zipfile

    if store.count():
        raise ValueError("Target must be empty")
    with zipfile.ZipFile(path) as archive:
        count = int(archive.read("count"))
        for offset in range(0, count, 128):
            store.add(**json.loads(archive.read(f"{offset}.json")))
        if store.count() != count:
            raise ValueError("Snapshot count mismatch")
        return count


if __name__ == "__main__":
    import os
    import argparse

    parser = argparse.ArgumentParser(
        description="Import vectors from a trusted DocMind backup into a new database"
    )
    parser.add_argument("snapshot")
    args = parser.parse_args()
    print(
        import_snapshot(args.snapshot, Collection(os.environ["DOCMIND_POSTGRES_DSN"])),
        "chunks imported",
    )
