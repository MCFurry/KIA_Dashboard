"""The login page and the cookie that remembers it.

A normal form instead of the browser's own login box, so password managers can fill it.
DASHBOARD_PASSWORD is the password; the user name is only there for password managers.
Without a password nobody gets in: this page can control the car.
The cookie holds only its end date and a signature. To sign everyone out, change the
password or delete /data/session.key.
"""

import hashlib
import hmac
import os
import secrets
import time
from html import escape
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

from flask import Response, g, jsonify, redirect, request

PASSWORD = os.getenv('DASHBOARD_PASSWORD', '')
KEY_FILE = Path('/data/session.key')
COOKIE = 'car'
MAX_AGE = 180 * 86400  # seconds, counted from the last visit
TRIES, WINDOW = 10, 15 * 60  # wrong passwords per address

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Car status: log in</title>
<style>
*{box-sizing:border-box}body{margin:0;min-height:100vh;min-height:100dvh;display:grid;place-items:center;padding:16px;font:16px/1.4 system-ui,sans-serif;color:#22303a;background:linear-gradient(#2c4a5e,#1b2a35)}
form{width:100%;max-width:340px;background:#fff;border-radius:14px;padding:24px;box-shadow:0 10px 40px #0005}h1{font-size:20px;margin:0 0 18px;text-align:center}
label{display:block;font-size:14px;color:#5c6b75;margin-bottom:12px}input{display:block;width:100%;margin-top:4px;padding:11px 12px;font:inherit;color:#22303a;border:1px solid #b9c4ca;border-radius:8px}
button{width:100%;padding:12px;font:inherit;font-weight:600;color:#fff;background:#1f6f8b;border:0;border-radius:8px;cursor:pointer;margin-top:4px}
input:focus-visible,button:focus-visible{outline:2px solid #1f6f8b;outline-offset:2px}.err{color:#a12a1a;margin:0 0 12px;font-size:14px}
</style>
</head>
<body>
<form method="post" action="/login">
<h1>Car status</h1>
{{error}}
<label>User name<input name="username" autocomplete="username" autocapitalize="none" spellcheck="false" value="car"></label>
<label>Password<input name="password" type="password" autocomplete="current-password" required autofocus></label>
<input type="hidden" name="next" value="{{next}}">
<button>Log in</button>
</form>
</body>
</html>"""


def _load_key():
    """Kept in a volume, so a rebuild does not sign everyone out."""
    try:
        key = bytes.fromhex(KEY_FILE.read_text().strip())
        if len(key) == 32:
            return key
    except (OSError, ValueError):
        pass  # first start
    key = secrets.token_bytes(32)
    try:
        KEY_FILE.touch(mode=0o600)
        KEY_FILE.write_text(key.hex() + '\n')
    except OSError as e:
        print(f'Cannot save {KEY_FILE} ({e}): everyone has to log in again after a restart')
    return key


_key = _load_key()
_failed = {}  # address: (count, until)
_lock = Lock()


def _same(a, b):
    return hmac.compare_digest(hashlib.sha256(a.encode()).digest(), hashlib.sha256(b.encode()).digest())


def _sign(until):
    return hmac.new(_key, f'{until}\n{PASSWORD}'.encode(), hashlib.sha256).hexdigest()


def _signed_in():
    until, _, signature = request.cookies.get(COOKIE, '').partition('.')
    if not PASSWORD or not (until.isascii() and until.isdigit() and len(until) < 12):
        return False
    return int(until) > time.time() and _same(signature, _sign(until))


def _remember(response):
    until = str(int(time.time()) + MAX_AGE)
    # Browsers send Sec-Fetch-Site only over https (or on localhost); plain http on the LAN must keep working.
    secure = request.headers.get('X-Forwarded-Proto') == 'https' or 'Sec-Fetch-Site' in request.headers
    response.set_cookie(
        COOKIE, f'{until}.{_sign(until)}', max_age=MAX_AGE, httponly=True, samesite='Lax', secure=secure
    )
    return response


def _local(path):
    """Only a path on this site."""
    parts = urlsplit(path) if path.isprintable() and '\\' not in path else None
    if not parts or parts.scheme or parts.netloc or not path.startswith('/') or path.startswith('//'):
        return '/'
    return path


def _page(path, status=401, error=''):
    if not PASSWORD:
        error = 'No password is set on the server yet (DASHBOARD_PASSWORD), so nobody can log in.'
    message = f'<p class="err" role="alert">{escape(error)}</p>' if error else ''
    body = PAGE.replace('{{error}}', message).replace('{{next}}', escape(_local(path)))
    response = Response(body, status, mimetype='text/html')
    response.headers['Cache-Control'] = 'no-store'
    response.headers['Content-Security-Policy'] = (
        "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"
    )
    return response


def _login():
    request.max_content_length = 4096  # Flask answers 413 above this
    path, now = request.form.get('next', '/'), time.time()
    # The last address in X-Forwarded-For is the one our own proxy saw.
    who = request.headers.get('X-Forwarded-For', '').split(',')[-1].strip() or request.remote_addr
    with _lock:
        for address in [a for a, (_, until) in _failed.items() if until < now]:
            del _failed[address]
        count = _failed.get(who, (0, 0))[0]
        if count >= TRIES:
            return _page(path, 429, 'Too many attempts. Try again in 15 minutes.')
        if not PASSWORD or not _same(request.form.get('password', ''), PASSWORD):
            _failed[who] = (count + 1, now + WINDOW)
            return _page(path, 401, 'That password is not correct.')
        _failed.pop(who, None)
    return _remember(redirect(_local(path), 303))


def protect(server):
    """Require a login for every request, including Dash's own and the buttons."""

    @server.before_request
    def check():
        if request.path == '/login':
            return _login() if request.method == 'POST' else redirect('/', 303)
        if _signed_in():
            g.signed_in = True
            return None
        if request.method == 'GET' and not request.path.startswith('/_dash'):
            return _page(request.full_path.rstrip('?'))
        return jsonify(error='not logged in'), 401

    @server.after_request
    def keep(response):
        if request.path == '/' and g.get('signed_in'):
            _remember(response)
            response.headers['Cache-Control'] = 'no-store'
        return response
