from time import monotonic
import observability


def test_langfuse_sdk_offline(monkeypatch):
    from langfuse import Langfuse
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
        InMemorySpanExporter,
    )
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.sampling import ALWAYS_ON

    sink = InMemorySpanExporter()
    sdk = Langfuse(
        public_key="pk-lf-test",
        secret_key="sk-lf-test",
        base_url="https://example.invalid",
        tracer_provider=TracerProvider(sampler=ALWAYS_ON),
        span_exporter=sink,
    )
    monkeypatch.setenv("DOCMIND_LANGFUSE", "1")
    monkeypatch.setattr(observability, "client", lambda: sdk)
    span = observability.begin("agent", "gemini-2.5-flash")
    observability.finish(
        span,
        {"status": "complete", "usage": [], "prompt": "PRIVATE_CANARY"},
        monotonic(),
    )
    sdk.flush()
    traces = sink.get_finished_spans()
    assert len(traces) == 1 and traces[0].name == "docmind.agent"
    assert "PRIVATE_CANARY" not in str(traces[0].attributes)
    assert "complete" in str(traces[0].attributes)
