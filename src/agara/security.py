"""Passwords, signed links, agent tokens and encryption at rest."""

import base64
import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from agara.config import get_settings

_hasher = PasswordHasher()
ISSUER = "ai-atlas"


@lru_cache
def _key(purpose: str) -> bytes:
    """A separate key per purpose, so a token made for one can never pass as another."""
    secret = get_settings().secret_key.get_secret_value().encode()
    return HKDF(SHA256(), 32, salt=None, info=purpose.encode()).derive(secret)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


# Checked when an email is unknown, so timing does not reveal who has an account.
_DUMMY_HASH = _hasher.hash(secrets.token_hex())


def verify_password(stored: str | None, password: str) -> bool:
    try:
        return _hasher.verify(stored or _DUMMY_HASH, password) and stored is not None
    except (VerificationError, InvalidHashError):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def encrypt(text: str) -> str:
    return Fernet(base64.urlsafe_b64encode(_key("encrypt"))).encrypt(text.encode()).decode()


def decrypt(token: str) -> str:
    return Fernet(base64.urlsafe_b64encode(_key("encrypt"))).decrypt(token.encode()).decode()


def _mac(purpose: str, data: bytes) -> bytes:
    return hmac.digest(_key(purpose), data, "sha256")


def sign_ask_link(ask_id: uuid.UUID) -> str:
    """The token in a link sent over WhatsApp. Nothing to store; it stops working with the ask."""
    raw = ask_id.bytes + _mac("ask-link", ask_id.bytes)[:18]
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def read_ask_link(token: str) -> uuid.UUID | None:
    try:
        raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
    except ValueError:
        return None
    if len(raw) != 34 or not hmac.compare_digest(raw[16:], _mac("ask-link", raw[:16])[:18]):
        return None
    return uuid.UUID(bytes=raw[:16])


def callback_token(ask_id: uuid.UUID) -> str:
    return _mac("a2a-callback", ask_id.bytes).hex()


def check_callback_token(ask_id: uuid.UUID, token: str) -> bool:
    return hmac.compare_digest(callback_token(ask_id).encode(), token.encode())


def issue_jwt(purpose: str, subject: str, audience: str, minutes: int = 5) -> str:
    issued = datetime.now(UTC)
    claims = {
        "iss": ISSUER,
        "sub": subject,
        "aud": audience,
        "iat": issued,
        "exp": issued + timedelta(minutes=minutes),
    }
    return jwt.encode(claims, _key(purpose), algorithm="HS256")


def read_jwt(purpose: str, token: str, audience: str) -> str | None:
    """The subject, or None if the token is not valid for this audience."""
    try:
        claims = jwt.decode(
            token,
            _key(purpose),
            algorithms=["HS256"],
            audience=audience,
            issuer=ISSUER,
            options={"require": ["exp", "sub", "aud", "iss"]},
        )
    except jwt.InvalidTokenError:
        return None
    return claims["sub"]
