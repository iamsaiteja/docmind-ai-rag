from time import monotonic
from types import SimpleNamespace
import pytest
from pydantic import ValidationError
from test_agent import planner
from test_privacy import client, headers
import main
import observability
import rate_agent


def corpus(**kwargs):
    owner = kwargs["where"].get("owner", "test")
    return dict(
        documents=[
            "Cement per bag ₹400\nCement per kg ₹3",
            "Cement per bag ₹430",
            "Cement per bag ₹1",
        ],
        metadatas=[
            dict(owner=o, source=s, page=1)
            for o, s in [(owner, "A"), (owner, "B"), ("foreign", "X")]
        ],
    )


@pytest.mark.parametrize(
    "operation,amount",
    [
        ("min", "400.00"),
        ("max", "430.00"),
        ("average", "415.00"),
        ("count", "2 distinct"),
        ("list", "₹430"),
    ],
)
def test_aggregate(operation, amount):
    text, sources = rate_agent.query(
        dict(item="cement", unit="bag", operation=operation),
        SimpleNamespace(get=corpus),
        "test",
        None,
    )
    assert amount in text and "₹1" not in text and "kg" not in text
    assert all(s["source"] in ["A", "B"] for s in sources)


def test_scope():
    collection = SimpleNamespace(get=corpus)
    plan = dict(item="cement", unit="bag", operation="list")
    text, _ = rate_agent.query(plan, collection, "test", "A")
    assert "₹400" in text and "₹430" not in text
    for extra in [
        dict(sql="SELECT 1"),
        dict(owner="foreign"),
        dict(operation="delete"),
    ]:
        with pytest.raises(ValidationError):
            rate_agent.query({**plan, **extra}, collection, "test", None)


def test_planner(client, planner, monkeypatch):
    actions, requests = planner
    actions.extend(
        [
            ("query_rates", dict(item="cement", unit="bag", operation="min")),
            ("finish", {}),
        ]
    )
    monkeypatch.setattr(main, "get_collection", lambda: SimpleNamespace(get=corpus))
    monkeypatch.setattr(
        main, "generate", lambda *a, **kw: [SimpleNamespace(text="INR 400")]
    )
    result = client.post(
        "/ask",
        headers=headers(client),
        json={"agent": True, "question": "Lowest cement rate per bag?"},
    ).json()
    assert "SQL rate" in result["steps"][0] and result["sources"][0]["source"] == "A"
    assert "400.00" in requests[1]["observations"][0]["result"]["excerpts"]


def test_telemetry(monkeypatch):
    events = []
    fake = SimpleNamespace(
        update=lambda **kw: events.append(kw), end=lambda: events.append("ended")
    )
    monkeypatch.setenv("DOCMIND_LANGFUSE", "1")
    monkeypatch.setattr(
        observability,
        "client",
        lambda: SimpleNamespace(start_observation=lambda **kw: fake),
    )
    span = observability.begin("compare", "azure")
    observability.finish(
        span, dict(usage=[10, 20], status="matched", text="secret"), monotonic()
    )
    assert (
        events[0]["metadata"]["reported_tokens"] == 30
        and events[-1] == "ended"
        and "secret" not in str(events)
    )
