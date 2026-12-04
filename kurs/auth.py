"""Telegram HMAC verification and opaque, database-backed same-origin sessions."""
import hashlib
import hmac
import json
import os
import re
import secrets
from dataclasses import dataclass, field
from datetime import timedelta
from urllib.parse import parse_qsl
from uuid import uuid4

from fastapi import HTTPException, Request

from .db import connect
from .domain import utcnow

COOKIE = "kurs_session"
AUTH_MAX_AGE = 300
AUTH_CLOCK_SKEW = 30
SESSION_SECONDS = 7 * 24 * 60 * 60


@dataclass(frozen=True)
class AuthConfig:
    bot_token: str = field(default="", repr=False)
    origins: tuple[str, ...] = ()
    secure_cookie: bool = True

    @classmethod
    def from_env(cls):
        return cls(os.getenv("KURS_TELEGRAM_BOT_TOKEN", ""),
                   tuple(x.strip() for x in os.getenv("KURS_APP_ORIGINS", "").split(",") if x.strip()),
                   os.getenv("KURS_COOKIE_SECURE", "1") != "0")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def verify_init_data(raw: str, token: str, now=None):
    """Verify original decoded field strings; never reserialize user before HMAC."""
    if not token:
        raise HTTPException(503, "Telegram authentication is not configured")
    try:
        if not isinstance(raw, str) or not 1 <= len(raw) <= 16384:
            raise ValueError()
        if re.search(r"%(?![0-9a-fA-F]{2})", raw):
            raise ValueError()
        pairs = parse_qsl(raw, keep_blank_values=True, strict_parsing=True,
                          encoding="utf-8", errors="strict", max_num_fields=32)
        fields = unique_object(pairs)
        if any(not re.fullmatch(r"[a-z_]+", k) or not v or "\n" in v or "\r" in v for k, v in pairs):
            raise ValueError()
        received = fields.pop("hash")
        if not re.fullmatch(r"[0-9a-f]{64}", received):
            raise ValueError()
        check = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
        secret = hmac.digest(b"WebAppData", token.encode(), "sha256")
        expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, received):
            raise ValueError()
        if not re.fullmatch(r"[0-9]{1,12}", fields["auth_date"]):
            raise ValueError()
        age = (now or utcnow()).timestamp() - int(fields["auth_date"])
        if age > AUTH_MAX_AGE or age < -AUTH_CLOCK_SKEW:
            raise ValueError()
        user = json.loads(fields["user"], object_pairs_hook=unique_object)
        if not isinstance(user, dict) or type(user.get("id")) is not int or not 0 < user["id"] < 2**52:
            raise ValueError()
        name = user.get("first_name")
        if not isinstance(name, str) or not name.strip() or len(name) > 256:
            raise ValueError()
        return {"telegram_id": user["id"], "first_name": name, "start_param": fields.get("start_param")}
    except (ValueError, KeyError, TypeError, UnicodeError, RecursionError):
        raise HTTPException(401, "Invalid or expired Telegram authentication") from None


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_token(token):
    return hashlib.sha256(("kurs-csrf:" + token).encode()).hexdigest()


def check_origin(request: Request, config: AuthConfig):
    if request.headers.get("origin") not in config.origins or request.headers.get("x-kurs-request") != "1":
        raise HTTPException(403, "Untrusted request origin")


def current_session(request: Request, dsn, config, *, write=False):
    token = request.cookies.get(COOKIE, "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise HTTPException(401, "Session required")
    with connect(dsn) as conn:
        row = conn.execute("""SELECT s.*, u.first_name, u.telegram_id FROM sessions s JOIN users u ON u.id=s.user_id
            WHERE token_hash=%s AND revoked_at IS NULL AND expires_at > %s""", (token_hash(token), utcnow())).fetchone()
    if not row:
        raise HTTPException(401, "Session expired")
    expected_user = request.headers.get('x-kurs-user')
    if expected_user is not None and expected_user != str(row['user_id']):
        raise HTTPException(409, 'Account changed')
    if write:
        check_origin(request, config)
        if not hmac.compare_digest(request.headers.get("x-csrf-token", ""), csrf_token(token)):
            raise HTTPException(403, "Invalid CSRF token")
        if request.headers.get("x-kurs-user") != str(row["user_id"]):
            raise HTTPException(409, "Account changed")
    return row


def issue_session(identity, raw, request, response, dsn, config):
    token = secrets.token_urlsafe(32)
    expiry = utcnow() + timedelta(seconds=SESSION_SECONDS)
    with connect(dsn) as conn, conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (identity["telegram_id"],))
        user = conn.execute("""INSERT INTO users(id,telegram_id,first_name) VALUES (%s,%s,%s)
            ON CONFLICT(telegram_id) DO UPDATE SET first_name=excluded.first_name, updated_at=now()
            RETURNING id,first_name,(xmax=0) AS new_user""", (uuid4(), identity["telegram_id"], identity["first_name"])).fetchone()
        conn.execute("INSERT INTO notification_preferences(user_id) VALUES (%s) ON CONFLICT DO NOTHING", (user["id"],))
        # Rotation invalidates the presented session, including on account changes.
        conn.execute("UPDATE sessions SET revoked_at=now() WHERE token_hash=%s", (token_hash(request.cookies.get(COOKIE, "")),))
        conn.execute("INSERT INTO sessions(token_hash,user_id,expires_at,launch_digest) VALUES (%s,%s,%s,%s)", (token_hash(token), user["id"], expiry, token_hash(raw)))
        from .analytics import app_launch, optional_tracking
        with optional_tracking(conn):
            app_launch(conn, identity, user, token_hash(raw))
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                        secure=config.secure_cookie, samesite="strict", path="/")
    from .analytics import is_admin
    return {"is_admin": is_admin(identity["telegram_id"]), "user": {"id": str(user["id"]), "first_name": user["first_name"]},
            "expires_at": expiry, "csrf_token": csrf_token(token), "launch_digest": token_hash(raw),
            "delivery": {"status": "not_activated", "messaging_permission": "unverified"}}
