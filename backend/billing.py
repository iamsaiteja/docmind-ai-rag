"""Optional Razorpay Pro checkout. Browser redirects never grant access."""
import hashlib
import hmac
import json
import os
import secrets
import time
from urllib.parse import urlsplit

import httpx
from fastapi import Depends, HTTPException, Request
from accounts import database, require_account, consume, PLANS, PLAN_DAYS

PRICE = PLANS['pro']['price_inr'] * 100


def checkout_mode():
    keys = ('RAZORPAY_KEY_ID', 'RAZORPAY_KEY_SECRET', 'RAZORPAY_WEBHOOK_SECRET')
    if not all(os.getenv(k) for k in keys):
        return None
    key = os.environ['RAZORPAY_KEY_ID']
    if key.startswith('rzp_test_'):
        return 'test'
    if (key.startswith('rzp_live_') and os.getenv('DOCMIND_ENABLE_LIVE_PAYMENTS') == 'yes'
            and os.getenv('DOCMIND_DURABLE') == 'yes'):
        return 'live'
    return None


def payment_link(ref, expires):
    try:
        response = httpx.post('https://api.razorpay.com/v1/payment_links',
                              auth=(os.environ['RAZORPAY_KEY_ID'], os.environ['RAZORPAY_KEY_SECRET']),
                              json={'amount': PRICE, 'currency': 'INR', 'accept_partial': False,
                                    'description': 'DocMind Pro - 30 days', 'reference_id': ref,
                                    'expire_by': expires, 'reminder_enable': False}, timeout=12)
        response.raise_for_status()
        link = response.json()
        parsed = urlsplit(link['short_url'])
        if (parsed.scheme != 'https' or parsed.hostname not in {'rzp.io', 'rzp.io.in', 'razorpay.com'}
                or not link['id'] or link['reference_id'] != ref):
            raise ValueError
        return link
    except (ValueError, TypeError, KeyError, httpx.HTTPError) as exc:
        raise HTTPException(502, 'Checkout unavailable. Please try later.') from exc


def add_routes(app):
    @app.post('/billing/link')
    def checkout(session=Depends(require_account)):
        mode = checkout_mode()
        if not mode:
            raise HTTPException(503, 'Online checkout is disabled.')
        uid = session['user_id']
        now = int(time.time())
        ref = secrets.token_hex(16)
        with database() as db:
            consume(db, [('checkout:' + uid, 12)])
            if db.execute('SELECT 1 FROM subscriptions WHERE user_id=? AND paid_until>?', (uid, now)).fetchone():
                raise HTTPException(409, 'Pro is already active.')
            old = db.execute('SELECT url FROM checkouts WHERE user_id=? AND mode=? AND expires>? AND paid=0',
                             (uid, mode, now)).fetchone()
            if old:
                if old['url']:
                    return {'url': old['url']}
                raise HTTPException(409, 'Checkout in progress. Try again shortly.')
            db.execute('INSERT INTO checkouts(ref,user_id,mode,expires) VALUES (?,?,?,?)',
                       (ref, uid, mode, now + 60))
        link = payment_link(ref, now + 3600)
        with database() as db:
            db.execute('UPDATE checkouts SET link_id=?,url=?,expires=? WHERE ref=?',
                       (link['id'], link['short_url'], now + 3600, ref))
        return {'url': link['short_url']}

    @app.post('/billing/webhook')
    async def webhook(request: Request):
        mode = checkout_mode()
        if not mode:
            raise HTTPException(503, 'Checkout disabled.')
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 65536:
                raise HTTPException(413, 'Event too large.')
            raw.extend(chunk)
        expected = hmac.new(os.environ['RAZORPAY_WEBHOOK_SECRET'].encode(), raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected.encode(), request.headers.get('x-razorpay-signature', '').encode()):
            raise HTTPException(400, 'Invalid signature.')
        try:
            event = json.loads(raw)
            if event['event'] != 'payment_link.paid':
                return {'ignored': True}
            link = event['payload']['payment_link']['entity']
            if (link['amount'] != PRICE or link['amount_paid'] != PRICE or
                    link['currency'] != 'INR' or link['status'] != 'paid'):
                raise ValueError
            ref, identifier = link['reference_id'], link['id']
        except (KeyError, TypeError, ValueError):
            raise HTTPException(400, 'Invalid payment.')
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(grant, ref, identifier, mode)


def grant(ref, identifier, mode):
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        order = db.execute('SELECT * FROM checkouts WHERE ref=? AND link_id=? AND mode=?',
                           (ref, identifier, mode)).fetchone()
        if not order:
            raise HTTPException(400, 'Unknown link.')
        if not order['paid']:
            db.execute('UPDATE checkouts SET paid=1 WHERE ref=?', (ref,))
            if mode == 'live':
                now, period = int(time.time()), PLAN_DAYS * 86400
                db.execute("""INSERT INTO subscriptions(user_id,paid_until) VALUES (?,?)
                            ON CONFLICT(user_id) DO UPDATE SET requested_at=NULL,
                            paid_until=max(paid_until,?)+?""", (order['user_id'], now + period, now, period))
    return {'ok': True, 'mode': mode}
