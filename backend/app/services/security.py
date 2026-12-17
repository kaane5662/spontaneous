from __future__ import annotations

from datetime import datetime, timedelta, timezone
import uuid

import jwt

from app.core.config import get_env_settings


def create_user_token(display_name: str, user_id: str | None = None) -> tuple[str, str]:
    """Issue a signed JWT for an authenticated Spontaneous user."""
    env = get_env_settings()
    uid = user_id or f"usr_{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)
    payload = {
        "sub": uid,
        "name": display_name.strip(),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=env.access_token_expire_minutes)).timestamp()),
    }
    token = jwt.encode(payload, env.jwt_secret_key, algorithm=env.jwt_algorithm)
    return uid, token


def decode_user_token(token: str) -> dict[str, str] | None:
    """Validate and decode a user JWT. Returns None if invalid or expired."""
    env = get_env_settings()
    try:
        decoded = jwt.decode(token, env.jwt_secret_key, algorithms=[env.jwt_algorithm])
        sub = decoded.get("sub")
        name = decoded.get("name")
        if not sub or not name:
            return None
        return {"user_id": str(sub), "display_name": str(name)}
    except jwt.PyJWTError:
        return None
