import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from app.config import settings
from app.dependencies import verify_session_token
from app.exceptions import ApiError
from httpx import AsyncClient


def create_test_jwt(payload: dict[str, Any], secret: str) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    h_b64 = base64.urlsafe_b64encode(json.dumps(header).encode()).rstrip(b"=").decode()
    p_b64 = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()

    signing_input = f"{h_b64}.{p_b64}".encode()
    sig = hmac.new(secret.encode(), signing_input, hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=").decode()

    return f"{h_b64}.{p_b64}.{sig_b64}"


def test_verify_session_token_valid() -> None:
    payload = {"accountId": "acc-123", "workspaceId": "ws-custom-1"}
    token = create_test_jwt(payload, settings.SESSION_SECRET)

    verified = verify_session_token(token, settings.SESSION_SECRET)
    assert verified["accountId"] == "acc-123"
    assert verified["workspaceId"] == "ws-custom-1"


def test_verify_session_token_tampered() -> None:
    payload = {"accountId": "acc-123", "workspaceId": "ws-custom-1"}
    token = create_test_jwt(payload, "wrong-secret")

    with pytest.raises(ApiError) as exc_info:
        verify_session_token(token, settings.SESSION_SECRET)
    assert exc_info.value.code == "UNAUTHORIZED"


def test_verify_session_token_expired() -> None:
    past = (datetime.now(UTC) - timedelta(days=1)).timestamp()
    payload = {"accountId": "acc-123", "exp": past}
    token = create_test_jwt(payload, settings.SESSION_SECRET)

    with pytest.raises(ApiError) as exc_info:
        verify_session_token(token, settings.SESSION_SECRET)
    assert exc_info.value.code == "UNAUTHORIZED"


@pytest.mark.asyncio
async def test_auth_bridge_via_cookie(client: AsyncClient) -> None:
    payload = {"accountId": "acc-cookie-user", "workspaceId": "00000000-0000-0000-0000-000000000001"}
    token = create_test_jwt(payload, settings.SESSION_SECRET)

    # Calling with session cookie
    resp = await client.get("/api/v1/projects", cookies={"session": token})
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)
