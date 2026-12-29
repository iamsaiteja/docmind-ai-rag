"""RAGAS retrieval evaluation using file:page IDs. No LLM or credentials required."""

import argparse
import asyncio
import json
import os
from pathlib import Path
from statistics import mean
import search

os.environ["RAGAS_DO_NOT_TRACK"] = "true"


def fixtures():
    corpus = {
        "documents": [
            "Cement per bag INR 400",
            "Steel per kg INR 60",
            "Painting warranty twelve months",
            "Cement per bag INR 430",
        ],
        "metadatas": [dict(source=f, page=1) for f in ("a", "b", "c", "d")],
    }
    # Exercise the application's keyword path without provider-generated embeddings.
    empty = {"documents": [[]], "metadatas": [[]], "distances": [[]]}
    for question, expected in [
        ("cement", ["a:1", "d:1"]),
        ("steel", ["b:1"]),
        ("painting warranty", ["c:1"]),
    ]:
        ranked = search.rank(question, corpus, empty, 4)
        yield {
            "retrieved_context_ids": [f"{m['source']}:{m['page']}" for _, m in ranked],
            "reference_context_ids": expected,
        }


async def evaluate(rows):
    from ragas.dataset_schema import SingleTurnSample
    from ragas.metrics._context_precision import IDBasedContextPrecision
    from ragas.metrics._context_recall import IDBasedContextRecall

    precision, recall = IDBasedContextPrecision(), IDBasedContextRecall()
    results = []
    for row in rows:
        if not row["reference_context_ids"]:
            raise ValueError("Expected at least one reference per query")
        sample = SingleTurnSample(
            retrieved_context_ids=row["retrieved_context_ids"],
            reference_context_ids=row["reference_context_ids"],
        )
        results.append(
            (
                await precision.single_turn_ascore(sample)
                if sample.retrieved_context_ids
                else 0.0,
                await recall.single_turn_ascore(sample)
                if sample.retrieved_context_ids
                else 0.0,
            )
        )
    if not results:
        raise ValueError("No queries")
    return dict(
        queries=len(results),
        precision=mean(p for p, r in results),
        recall=mean(r for p, r in results),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--jsonl", type=Path)
    args = cli.parse_args()
    rows = (
        [
            json.loads(line)
            for line in args.jsonl.read_text().splitlines()
            if line.strip()
        ]
        if args.jsonl
        else fixtures()
    )
    metrics = asyncio.run(evaluate(rows))
    print(json.dumps(metrics))
    if not args.jsonl and min(metrics["precision"], metrics["recall"]) < 0.99:
        raise SystemExit("Fixture retrieval regression")
