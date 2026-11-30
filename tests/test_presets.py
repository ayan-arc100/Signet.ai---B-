import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_presets_lifecycle(client: AsyncClient) -> None:
    # 1. Create first preset of kind "avatar" -> should be auto-default
    res1 = await client.post(
        "/api/v1/presets",
        json={"kind": "avatar", "name": "Avatar 1", "config": {"previewUrl": "/av1.png"}},
    )
    assert res1.status_code == 201
    p1 = res1.json()
    assert p1["name"] == "Avatar 1"
    assert p1["isDefault"] is True

    # 2. Create second preset of kind "avatar" -> should NOT be default
    res2 = await client.post(
        "/api/v1/presets",
        json={"kind": "avatar", "name": "Avatar 2", "config": {"previewUrl": "/av2.png"}},
    )
    assert res2.status_code == 201
    p2 = res2.json()
    assert p2["isDefault"] is False

    # 3. Attempt to archive the default preset -> should fail with 409 CONFLICT
    archive_default_res = await client.post(f"/api/v1/presets/{p1['id']}/archive")
    assert archive_default_res.status_code == 409
    assert archive_default_res.json()["code"] == "CONFLICT"

    # 4. Set p2 as default -> clears p1 default
    set_default_res = await client.post(f"/api/v1/presets/{p2['id']}/default")
    assert set_default_res.status_code == 200
    assert set_default_res.json()["isDefault"] is True

    # Now p1 is not default, so it can be archived
    archive_p1_res = await client.post(f"/api/v1/presets/{p1['id']}/archive")
    assert archive_p1_res.status_code == 200
    assert archive_p1_res.json()["archivedAt"] is not None

    # Listing without include_archived excludes p1
    list_active = await client.get("/api/v1/presets?kind=avatar")
    assert list_active.status_code == 200
    active_ids = [p["id"] for p in list_active.json()]
    assert p1["id"] not in active_ids
    assert p2["id"] in active_ids

    # Listing with include_archived includes p1
    list_all = await client.get("/api/v1/presets?kind=avatar&include_archived=true")
    assert list_all.status_code == 200
    all_ids = [p["id"] for p in list_all.json()]
    assert p1["id"] in all_ids

    # Restoring p1
    restore_res = await client.post(f"/api/v1/presets/{p1['id']}/restore")
    assert restore_res.status_code == 200
    assert restore_res.json()["archivedAt"] is None
