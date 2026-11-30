"""JWT identity (ARCHITECTURE §11). The role comes ONLY from a signed token — never from headers or chat text.

Demo users live in code (passwords hashed with scrypt); a real deployment would back this with an IdP.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time
from dataclasses import dataclass

import jwt

import app.db.settings  # noqa: F401  (loads .env)
from app.auth.roles import ROLE_PERMISSIONS

ALGORITHM = "HS256"
TTL_S = 8 * 3600
_DEV_SECRET = "dev-only-change-me-0123456789abcdef"   # ≥32 bytes for HS256


def _secret() -> str:
    return os.getenv("JWT_SECRET", _DEV_SECRET)


def _hash(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()


@dataclass(frozen=True)
class User:
    username: str
    role: str
    salt: str
    password_hash: str


DEMO_PASSWORD = "demo123"
DEMO_USERS = {u.username: u for u in (
    User(name, role, f"salt-{name}", _hash(DEMO_PASSWORD, f"salt-{name}"))
    for name, role in [("lan.cs", "cs_agent"), ("minh.ops", "ops"), ("hoa.finance", "finance"),
                       ("tuan.finance", "finance"), ("admin", "admin")])}


class AuthError(Exception):
    pass


def authenticate(username: str, password: str) -> User:
    user = DEMO_USERS.get(username)
    # compare against a dummy hash for unknown users so timing does not reveal which usernames exist
    expected = user.password_hash if user else _hash("x", "salt-unknown")
    ok = hmac.compare_digest(_hash(password, user.salt if user else "salt-unknown"), expected)
    if not (user and ok):
        raise AuthError("invalid credentials")
    return user


def issue_token(user: User, now: float | None = None, ttl_s: int = TTL_S) -> str:
    now = time.time() if now is None else now
    return jwt.encode({"sub": user.username, "role": user.role, "iat": int(now), "exp": int(now + ttl_s)},
                      _secret(), algorithm=ALGORITHM)


def verify_token(token: str) -> tuple[str, str]:
    try:
        claims = jwt.decode(token, _secret(), algorithms=[ALGORITHM], options={"require": ["sub", "role", "exp"]})
    except jwt.PyJWTError as e:
        raise AuthError(type(e).__name__) from None
    if claims["role"] not in ROLE_PERMISSIONS:
        raise AuthError("unknown role")
    return claims["sub"], claims["role"]
