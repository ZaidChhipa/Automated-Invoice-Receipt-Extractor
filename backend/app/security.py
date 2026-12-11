from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from app.config import get_settings


AUTH_COOKIE = "autobill_session"
SESSION_DURATION = timedelta(days=7)
PASSWORD_HASHER = PasswordHash.recommended()
TOKEN_ISSUER = "autobill-api"


def hash_password(password: str) -> str:
    return PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return PASSWORD_HASHER.verify(password, password_hash)


def create_session_token(user_id: str) -> str:
    secret = get_settings().auth_secret_key
    if len(secret) < 32:
        raise RuntimeError("AUTH_SECRET_KEY must contain at least 32 characters.")
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": user_id,
            "iat": now,
            "exp": now + SESSION_DURATION,
            "iss": TOKEN_ISSUER,
        },
        secret,
        algorithm="HS256",
    )


def decode_session_token(token: str) -> str | None:
    secret = get_settings().auth_secret_key
    if len(secret) < 32:
        return None
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            issuer=TOKEN_ISSUER,
            options={"require": ["exp", "sub", "iss"]},
        )
    except jwt.InvalidTokenError:
        return None
    subject = payload.get("sub")
    return subject if isinstance(subject, str) else None
