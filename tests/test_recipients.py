import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_saved_recipients_lifecycle(client: AsyncClient) -> None:
    # 1. Save new recipient
    rcp_data = {
        "name": "Alex Mercer",
        "role": "Managing Director",
        "company": "Apex Capital",
        "email": "alex@apex.example",
        "industry": "Finance",
        "businessPriorities": ["alpha generation", "risk"],
        "personalisation": "high",
    }
    save_res = await client.post("/api/v1/recipients", json=rcp_data)
    assert save_res.status_code == 201
    created = save_res.json()
    assert created["id"].startswith("rcp_")
    assert created["name"] == "Alex Mercer"
    assert created["businessPriorities"] == ["alpha generation", "risk"]

    # 2. List recipients
    list_res = await client.get("/api/v1/recipients")
    assert list_res.status_code == 200
    recipients = list_res.json()
    assert any(r["id"] == created["id"] for r in recipients)

    # 3. Hard delete recipient (rule §7.3)
    del_res = await client.delete(f"/api/v1/recipients/{created['id']}")
    assert del_res.status_code == 204

    # 4. Deleting non-existent recipient returns 404 NOT_FOUND
    del_again_res = await client.delete(f"/api/v1/recipients/{created['id']}")
    assert del_again_res.status_code == 404
    assert del_again_res.json()["code"] == "NOT_FOUND"
