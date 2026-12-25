"""
Unit tests for the OAuth helpers (pure URL building + id_token decode).
Real HTTP calls to Google are not exercised here.
"""
from urllib.parse import parse_qs, urlparse

from app.calendar.google_oauth import SCOPES, build_authorize_url, _email_from_id_token


def test_build_authorize_url_includes_required_params():
    url = build_authorize_url(
        client_id="abc.apps.googleusercontent.com",
        redirect_uri="http://localhost:8000/v1/calendar/callback",
        state="xyz",
    )
    parsed = urlparse(url)
    assert parsed.scheme == "https"
    assert parsed.netloc == "accounts.google.com"
    qs = parse_qs(parsed.query)
    assert qs["client_id"] == ["abc.apps.googleusercontent.com"]
    assert qs["redirect_uri"] == ["http://localhost:8000/v1/calendar/callback"]
    assert qs["response_type"] == ["code"]
    assert qs["access_type"] == ["offline"]
    assert qs["prompt"] == ["consent"]
    assert qs["state"] == ["xyz"]
    # All our scopes are in the single scope param, space-separated.
    assert set(qs["scope"][0].split()) == set(SCOPES)


def test_email_from_id_token_reads_payload():
    # Minimal unsigned JWT: header.payload.signature (base64url, no padding).
    import base64, json

    def b64(obj: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()

    token = ".".join([
        b64({"alg": "none"}),
        b64({"email": "grace@example.com", "sub": "123"}),
        "sig",
    ])
    assert _email_from_id_token(token) == "grace@example.com"


def test_email_from_id_token_returns_none_on_malformed():
    assert _email_from_id_token("not.a.token") is None
    assert _email_from_id_token("") is None
