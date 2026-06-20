import hashlib
import secrets
import time
from datetime import datetime, timedelta

from .config import (
    PBKDF2_ITERATIONS, PBKDF2_ALGO, PBKDF2_DK_LEN,
    AUTH_PATH, load_json, save_json,
)

TOKEN_MAX_AGE = timedelta(hours=24)
LOGIN_ATTEMPTS = {}
LOGIN_MAX = 5
LOGIN_WINDOW = 60


def hash_password(pw):
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        PBKDF2_ALGO, pw.encode(), salt.encode(),
        PBKDF2_ITERATIONS, dklen=PBKDF2_DK_LEN,
    )
    return f"{salt}:{PBKDF2_ITERATIONS}:{dk.hex()}"


def verify_password(stored, pw):
    if not stored:
        return False
    parts = stored.split(':')
    if len(parts) == 2:
        salt, h = parts
        return hashlib.sha256((salt + pw).encode()).hexdigest() == h
    salt, iterations, h = parts
    dk = hashlib.pbkdf2_hmac(
        PBKDF2_ALGO, pw.encode(), salt.encode(),
        int(iterations), dklen=PBKDF2_DK_LEN,
    )
    return dk.hex() == h


def check_token(request_handler):
    auth = load_json(AUTH_PATH, {})
    header = request_handler.headers.get('Authorization', '')
    now = datetime.now()
    if header.startswith('Bearer '):
        token = header[7:]
        for t in auth.get('tokens', []):
            created = t.get('created')
            if created:
                try:
                    dt = datetime.fromisoformat(created)
                    if now - dt > TOKEN_MAX_AGE:
                        continue
                except ValueError:
                    continue
            if t['token'] == token:
                return True
    return False


def clean_expired_tokens():
    auth = load_json(AUTH_PATH, {})
    now = datetime.now()
    kept = [
        t for t in auth.get('tokens', [])
        if t.get('created')
        and (now - datetime.fromisoformat(t['created'])) <= TOKEN_MAX_AGE
    ]
    if len(kept) != len(auth.get('tokens', [])):
        auth['tokens'] = kept
        save_json(AUTH_PATH, auth)


def check_login_rate(ip):
    now_ts = time.time()
    LOGIN_ATTEMPTS[ip] = [
        t for t in LOGIN_ATTEMPTS.get(ip, [])
        if now_ts - t < LOGIN_WINDOW
    ]
    return len(LOGIN_ATTEMPTS[ip]) < LOGIN_MAX


def record_login_failure(ip):
    LOGIN_ATTEMPTS[ip].append(time.time())


def clear_login_attempts(ip):
    LOGIN_ATTEMPTS.pop(ip, None)
