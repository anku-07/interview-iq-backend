from datetime import UTC, datetime, timedelta
from hmac import digest
from secrets import compare_digest, token_urlsafe

from app.core.config import ADMIN_PASSWORD, ADMIN_USERNAME
from app.repositories.admin_session_repository import (
    create_admin_session,
    delete_admin_session,
    has_active_admin_session,
)

ADMIN_SESSION_LIFETIME = timedelta(hours=8)


def admin_auth_configured() -> bool:
    return bool(ADMIN_USERNAME and ADMIN_PASSWORD)


def _session_id(token: str) -> str:
    # Changing the configured credentials invalidates existing browser sessions.
    key = (ADMIN_PASSWORD or "").encode()
    return digest(key, f"{ADMIN_USERNAME}\0{token}".encode(), "sha256").hex()


async def authenticate_admin(username: str, password: str) -> str | None:
    expected_password = ADMIN_PASSWORD
    if not expected_password or not ADMIN_USERNAME:
        return None

    username_matches = compare_digest(username.encode(), ADMIN_USERNAME.encode())
    password_matches = compare_digest(password.encode(), expected_password.encode())
    if not (username_matches and password_matches):
        return None

    token = token_urlsafe(32)
    await create_admin_session(_session_id(token), datetime.now(UTC) + ADMIN_SESSION_LIFETIME)
    return token


async def verify_admin_session(token: str | None) -> bool:
    if not token or not admin_auth_configured():
        return False
    return await has_active_admin_session(_session_id(token), datetime.now(UTC))


async def revoke_admin_session(token: str | None) -> None:
    if token and admin_auth_configured():
        await delete_admin_session(_session_id(token))
