import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_get_settings_auto_upsert_defaults(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/settings")
    assert resp.status_code == 200
    data = resp.json()

    # Must default to all-false tracking
    assert data["tracking"]["opens"] is False
    assert data["tracking"]["clicks"] is False
    assert data["tracking"]["discloseToRecipient"] is False

    # Must default to 0 retention (keep)
    assert data["retention"]["reportDays"] == 0
    assert data["retention"]["packageDays"] == 0
    assert data["retention"]["purgeRecipientWithProject"] is False


@pytest.mark.asyncio
async def test_patch_settings_shallow_merge(client: AsyncClient) -> None:
    # 1. Update opens tracking only
    patch_payload = {
        "tracking": {
            "opens": True,
        },
    }
    resp = await client.patch("/api/v1/settings", json=patch_payload)
    assert resp.status_code == 200
    data = resp.json()

    assert data["tracking"]["opens"] is True
    # Clicks should remain untouched False
    assert data["tracking"]["clicks"] is False
    assert data["retention"]["reportDays"] == 0


@pytest.mark.asyncio
async def test_get_usage(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/usage")
    assert resp.status_code == 200
    data = resp.json()

    assert "periodStart" in data
    assert "periodEnd" in data
    assert "videoQuota" in data
    assert "emailQuota" in data
    assert data["currency"] == "USD"

