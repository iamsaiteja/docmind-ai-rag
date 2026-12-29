"""Bounded operational audit. Never store inputs, output, filenames or user identifiers."""

import logging
import re
import time
from collections import Counter
from accounts import database


def category(question):
    for topic, words in [
        ("cost", r"price|rate|cost|total|₹|amount"),
        ("summary", r"summar|overview"),
        ("comparison", r"compare|difference|versus"),
    ]:
        if re.search(words, question, re.I):
            return topic
    return "other"


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS agent_log(
      id INTEGER PRIMARY KEY, at INTEGER, kind TEXT, topic TEXT, outcome TEXT,
      ms INTEGER, tokens INTEGER, model TEXT, policy TEXT)""")


def record(question, start, kind, model, status, usage):
    try:
        with database() as db:
            init(db)
            tokens = sum(usage) if usage and None not in usage else None
            db.execute(
                "INSERT INTO agent_log VALUES(NULL,?,?,?,?,?,?,?,?)",
                (
                    int(time.time()),
                    kind,
                    category(question),
                    status,
                    int((time.monotonic() - start) * 1000),
                    tokens,
                    model,
                    "v1",
                ),
            )
            db.execute(
                "DELETE FROM agent_log WHERE at < ? OR id <= (SELECT MAX(id)-10000 FROM agent_log)",
                (int(time.time()) - 2592000,),
            )
    except Exception:
        logging.getLogger(__name__).warning("Agent audit write unavailable")


def report():
    with database() as db:
        init(db)
        rows = [
            dict(row)
            for row in db.execute(
                "SELECT * FROM agent_log WHERE at >= ? ORDER BY id DESC LIMIT 200",
                (int(time.time()) - 2592000,),
            )
        ]
    drift = None
    if len(rows) >= 100:
        recent, baseline = [
            Counter(r["topic"] for r in sample) for sample in (rows[:50], rows[50:100])
        ]
        drift = (
            sum(abs(recent[k] - baseline[k]) for k in recent.keys() | baseline.keys())
            / 100
        )
    return dict(
        requests=len(rows),
        outcomes=Counter(r["outcome"] for r in rows),
        mean_ms=round(sum(r["ms"] for r in rows) / max(1, len(rows))),
        drift=drift,
        alert=drift is not None and drift >= 0.3,
        known_tokens=sum(r["tokens"] or 0 for r in rows),
        metered=sum(r["tokens"] is not None for r in rows),
        recent=rows[:10],
    )
