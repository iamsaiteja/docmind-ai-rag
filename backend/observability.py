"""Opt-in Langfuse export of bounded operational metadata only."""

import logging
import os
from functools import lru_cache
from time import monotonic


@lru_cache(maxsize=1)
def client():
    from langfuse import Langfuse
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.sampling import ALWAYS_ON

    return Langfuse(
        public_key=os.environ["LANGFUSE_PUBLIC_KEY"],
        secret_key=os.environ["LANGFUSE_SECRET_KEY"],
        base_url=os.environ["LANGFUSE_BASE_URL"],
        timeout=3,
        tracer_provider=TracerProvider(sampler=ALWAYS_ON),
    )


def begin(kind, model):
    if os.getenv("DOCMIND_LANGFUSE") != "1":
        return None
    try:
        return client().start_observation(
            name="docmind." + kind,
            as_type="agent",
            metadata={"provider_model": model, "policy": "v1"},
        )
    except Exception:
        logging.getLogger(__name__).warning("Langfuse unavailable")
        return None


def finish(span, audit, start):
    if span is None:
        return
    try:
        usage = audit["usage"]
        metadata = {
            "outcome": audit["status"],
            "elapsed_ms": round((monotonic() - start) * 1000),
        }
        if usage and None not in usage:
            metadata["reported_tokens"] = sum(usage)
        span.update(
            metadata=metadata,
            level="ERROR" if audit["status"] == "error" else "DEFAULT",
        )
    except Exception:
        logging.getLogger(__name__).warning("Langfuse metadata unavailable")
    finally:
        try:
            span.end()
        except Exception:
            logging.getLogger(__name__).warning("Langfuse span unavailable")
