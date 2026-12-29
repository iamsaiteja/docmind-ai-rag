"""Read-only aggregate plans over explicit rates in the selected account's chunks."""

from contextlib import closing
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
import logging
import os
import re
import sqlite3
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    item: str = Field(min_length=1, max_length=60, pattern=r"^[\w /-]+$")
    unit: str = Field(min_length=1, max_length=16, pattern=r"^\w+$")
    operation: Literal["min", "max", "average", "list", "count"]


LINE = re.compile(
    r"([\w /-]{1,60}?)\s+per\s+(\w{1,16})\s*[:=-]?\s*(?:INR|₹)\s*(\d{1,8}(?:\.\d{1,2})?)",
    re.I,
)


def query(args, collection, owner, document):
    plan = Plan.model_validate(args)
    where = {"owner": owner}
    if document:
        where = {"$and": [where, {"source": document}]}
    corpus = collection.get(where=where, include=["documents", "metadatas"])
    rows = set()
    for chunk, meta in zip(corpus["documents"], corpus["metadatas"], strict=True):
        if meta.get("owner") != owner or (document and document != meta["source"]):
            continue
        for raw in chunk.splitlines():
            m = LINE.fullmatch(raw.strip())
            if m:
                item, unit, value = m.groups()
                rows.add(
                    (
                        item.casefold(),
                        unit.casefold(),
                        int(Decimal(value) * 100),
                        meta["source"],
                        meta.get("page", 1),
                        raw.strip(),
                    )
                )
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE rates(item TEXT, unit TEXT, paise INTEGER, file TEXT, page INTEGER, line TEXT)"
        )
        db.executemany("INSERT INTO rates VALUES(?,?,?,?,?,?)", sorted(rows))
        db.execute("PRAGMA query_only=ON")
        params = (plan.item.casefold(), plan.unit.casefold())
        count, total, low, high = db.execute(
            "SELECT count(*),sum(paise),min(paise),max(paise) FROM rates WHERE item=? AND unit=?",
            params,
        ).fetchone()
        if not count:
            return "", []
        selected = {"min": low, "max": high}.get(plan.operation)
        sample = db.execute(
            """SELECT file,page,line FROM rates WHERE item=? AND unit=?
          AND (? IS NULL OR paise=?) ORDER BY paise,file,page LIMIT 10""",
            (*params, selected, selected),
        ).fetchall()
    sources = [dict(source=f, page=p, snippet=s) for f, p, s in sample]
    value = Decimal(total) / count if plan.operation == "average" else selected
    heading = f"{plan.item} per {plan.unit}: {count} distinct listed lines, showing {len(sample)}."
    if value is not None:
        amount = (Decimal(value) / 100).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
        heading += f" {plan.operation} INR {amount}."
    return heading + "\n" + "\n".join(
        f"[{f}, page {p}]\n{s}" for f, p, s in sample
    ), sources


@lru_cache(maxsize=1)
def load_router(path):
    from transformers import AutoTokenizer, AutoModelForSequenceClassification

    return (
        AutoTokenizer.from_pretrained(path, local_files_only=True),
        AutoModelForSequenceClassification.from_pretrained(
            path, local_files_only=True, use_safetensors=True
        ).eval(),
    )


def hint(question):
    path = os.getenv("DOCMIND_ROUTER_DIR")
    if not path:
        return ""
    try:
        import torch

        tokenizer, model = load_router(path)
        with torch.inference_mode():
            logits = model(
                **tokenizer(
                    question, truncation=True, max_length=64, return_tensors="pt"
                )
            ).logits[0]
            prob, idx = logits.softmax(0).max(0)
            name = model.config.id2label[int(idx)]
            if float(prob) >= 0.80 and name in {
                "query_rates",
                "boq_total",
                "search_documents",
            }:
                return "\nOptional tool suggestion: " + name
    except Exception:
        logging.getLogger(__name__).warning("Local router unavailable")
    return ""
