"""Single-use recovery codes sent only to the registered password account."""
import hashlib
import logging
import os
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage

from fastapi import BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, Field
from accounts import client_scope, consume, database, login_email, password_hash


class Forgot(BaseModel):
    email: str = Field(max_length=254)


class Reset(BaseModel):
    code: str = Field(min_length=32, max_length=100)
    password: str = Field(min_length=12, max_length=128)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def send_code(email, code):
    msg = EmailMessage()
    msg['From'] = os.environ['SMTP_FROM']
    msg['To'] = email
    msg['Subject'] = 'DocMind password reset'
    msg.set_content(f'Enter this code in DocMind within 15 minutes.\n\n{code}\n\nIf you did not request this, ignore this email.')
    with smtplib.SMTP_SSL(os.environ['SMTP_HOST'], int(os.getenv('SMTP_PORT', '465')),
                         context=ssl.create_default_context(), timeout=10) as mail:
        mail.login(os.environ['SMTP_USER'], os.environ['SMTP_PASSWORD'])
        mail.send_message(msg)


def deliver(email, code):
    try:
        send_code(email, code)
    except Exception:
        logging.getLogger(__name__).warning('Reset email delivery failed')
        with database() as db:
            db.execute('DELETE FROM resets WHERE digest=?', (digest(code),))


def add_routes(app):
    @app.post('/auth/forgot')
    def forgot(data: Forgot, request: Request, tasks: BackgroundTasks):
        if not all(os.getenv(k) for k in ('SMTP_HOST', 'SMTP_FROM', 'SMTP_USER', 'SMTP_PASSWORD')):
            raise HTTPException(503, 'Email recovery is not configured. Contact the operator.')
        email = login_email(data.email)
        with database() as db:
            consume(db, [('forgot:' + client_scope(request), 15), ('send:' + digest(email), 4)])
            user = db.execute("SELECT id FROM users WHERE email=? AND password_hash!='' AND is_admin=0",
                              (email,)).fetchone()
            if user:
                code = secrets.token_urlsafe(32)
                db.execute('INSERT OR REPLACE INTO resets VALUES (?,?,?)',
                           (user['id'], digest(code), int(time.time()) + 900))
                tasks.add_task(deliver, email, code)
        return {'ok': True}

    @app.post('/auth/reset')
    def reset(data: Reset, request: Request):
        with database() as db:
            consume(db, [('reset:' + client_scope(request), 25)])
        token = digest(data.code.strip())
        with database() as db:
            row = db.execute('SELECT user_id FROM resets WHERE digest=? AND expires>?',
                             (token, int(time.time()))).fetchone()
        if not row:
            raise HTTPException(400, 'Invalid or expired code.')
        salt = secrets.token_hex(16)
        hashed = password_hash(data.password, salt)
        with database() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('DELETE FROM resets WHERE digest=? AND expires>?', (token, int(time.time()))).rowcount:
                raise HTTPException(400, 'Invalid or expired code.')
            db.execute('UPDATE users SET salt=?, password_hash=? WHERE id=?', (salt, hashed, row['user_id']))
            db.execute('DELETE FROM sessions WHERE user_id=?', (row['user_id'],))
        return {'ok': True}
