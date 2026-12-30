"""RAGAS exact match for short factual answers from the DocMind demo guide."""
import asyncio
import os
import sys
os.environ["RAGAS_DO_NOT_TRACK"] = "true"
import httpx
from ragas import SingleTurnSample
from ragas.metrics import ExactMatch

cases = [
    ("For how many days can members borrow books? Answer with digits only.", "14"),
    ("How many books can members borrow? Answer with digits only.", "3"),
]


async def run(live):
    metric = ExactMatch()
    async def score(answer, reference):
        return await metric.single_turn_ascore(SingleTurnSample(response=answer.strip(), reference=reference))
    assert await score("14", "14") == 1 and await score("15", "14") == 0
    print("Scorer controls passed")
    if not live:
        return
    with httpx.Client(base_url="https://docmind-12ms.onrender.com", timeout=90) as api:
        token = api.post("/sessions").raise_for_status().json()["token"]
        api.headers["Authorization"] = "Bearer " + token
        results = []
        try:
            for question, reference in cases:
                data = api.post("/ask", json={"question": question}).raise_for_status().json()
                if not any(s.get("source") == "Sample library guide" for s in data["sources"]):
                    raise ValueError("Missing sample citation")
                results.append(await score(data["answer"], reference))
        finally:
            api.post("/auth/logout")
        print("Live exact matches:", sum(results), "/", len(results))
        if not all(results):
            raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1:] == ["--live"]))
