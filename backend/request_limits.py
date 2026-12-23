"""Bound expensive requests and keep API responses out of shared caches."""
import asyncio
import time
from threading import BoundedSemaphore

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse


class RequestLimits:
    def __init__(self, app):
        self.app = app
        auth = BoundedSemaphore(12)
        answers = BoundedSemaphore(4)
        self.waiting = BoundedSemaphore(100)
        self.limits = {
            '/auth/forgot': auth,
            '/auth/reset': auth,
            '/boq': BoundedSemaphore(2),
            '/billing/link': BoundedSemaphore(4),
            '/auth/login': auth,
            '/auth/register': auth,
            '/auth/firebase': auth,
            '/upload-pdf': BoundedSemaphore(2),
            '/ask': answers,
            '/ask-stream': answers,
        }

    async def admit(self, limit, path):
        if limit.acquire(blocking=False):
            return True
        if path not in ('/ask', '/ask-stream') or not self.waiting.acquire(blocking=False):
            return False
        try:
            # Absorb short bursts without occupying any FastAPI thread pool slots.
            until = time.monotonic() + 3
            while time.monotonic() < until:
                await asyncio.sleep(.02)
                if limit.acquire(blocking=False):
                    return True
            return False
        finally:
            self.waiting.release()

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            await self.app(scope, receive, send)
            return

        async def send_private(message):
            if message['type'] == 'http.response.start':
                headers = MutableHeaders(scope=message)
                headers['Cache-Control'] = 'no-store'
                headers['X-Content-Type-Options'] = 'nosniff'
                headers['X-Frame-Options'] = 'DENY'
                headers['Referrer-Policy'] = 'no-referrer'
            await send(message)

        path = scope['path'].rstrip('/')
        limit = self.limits.get(path) if scope['method'] == 'POST' else None
        if limit is not None and not await self.admit(limit, path):
            response = JSONResponse(
                {'detail': 'DocMind is busy. Please try again in a few seconds.'},
                status_code=503,
                headers={'Retry-After': '5'},
            )
            await response(scope, receive, send_private)
            return

        try:
            await self.app(scope, receive, send_private)
        finally:
            if limit is not None:
                limit.release()
