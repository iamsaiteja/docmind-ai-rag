"""Bounded Gemini retries. Do not log provider payloads or replay a partial stream."""
import logging
import math
import time

logger = logging.getLogger(__name__)


def status(error):
    code = getattr(error, 'code', None)
    return code if isinstance(code, int) and 400 <= code <= 599 else None


def delay(error):
    if status(error) not in (429, 500, 502, 503, 504):
        return None
    headers = getattr(getattr(error, 'response', None), 'headers', {}) or {}
    hints = [headers.get('retry-after')]
    body = getattr(error, 'details', None)
    if isinstance(body, dict):
        data = body.get('error', body)
        if isinstance(data, dict) and isinstance(data.get('details'), list):
            hints.extend(d.get('retryDelay') for d in data['details'] if isinstance(d, dict))
    seconds = 3 if status(error) == 429 else 1
    for hint in hints:
        if hint is not None:
            try:
                value = float(str(hint).removesuffix('s'))
            except ValueError:
                return None
            if not math.isfinite(value) or value > 15:
                return None
            seconds = max(seconds, value)
    return seconds


def stream(factory):
    started = time.monotonic()
    emitted = False
    try:
        for chunk in factory():
            emitted = True
            yield chunk
        return
    except Exception as exc:
        wait = delay(exc)
        if emitted or wait is None or time.monotonic() - started + wait > 25:
            raise
        logger.warning('Gemini retry status=%s delay=%s', status(exc), wait)
    time.sleep(wait)
    yield from factory()


def call(factory):
    return next(stream(lambda: iter([factory()])))


def failure(error, fallback):
    code = status(error)
    logger.warning('Model call failed type=%s status=%s', type(error).__name__, code)
    if code == 429:
        return 429, 'AI provider quota or rate limit reached. Please try later.'
    if code in (500, 502, 503, 504):
        return 503, 'AI provider is busy. Please retry later.'
    return 502, fallback
