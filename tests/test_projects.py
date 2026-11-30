import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_create_and_get_project(client: AsyncClient) -> None:
    # 1. Create project with default name
    res = await client.post("/api/v1/projects")
    assert res.status_code == 201
    created = res.json()
    assert created["id"].startswith("prj_")
    assert created["name"] == "Untitled project"
    assert created["status"] == "draft"
    assert "createdAt" in created
    assert "updatedAt" in created

    # 2. Get project by ID
    get_res = await client.get(f"/api/v1/projects/{created['id']}")
    assert get_res.status_code == 200
    fetched = get_res.json()
    assert fetched["id"] == created["id"]
    assert fetched["name"] == "Untitled project"

    # 3. Create project with custom name
    custom_res = await client.post(
        "/api/v1/projects",
        json={"name": "Annual Review 2026"},
    )
    assert custom_res.status_code == 201
    assert custom_res.json()["name"] == "Annual Review 2026"


@pytest.mark.asyncio
async def test_get_nonexistent_project_returns_404_contract(client: AsyncClient) -> None:
    res = await client.get("/api/v1/projects/prj_nonexistent")
    assert res.status_code == 404
    data = res.json()
    # Contract with lib/api/errors.ts: code must be NOT_FOUND
    assert data["code"] == "NOT_FOUND"
    assert data["retryable"] is False


@pytest.mark.asyncio
async def test_list_and_search_projects(client: AsyncClient) -> None:
    await client.post("/api/v1/projects", json={"name": "Alpha Project"})
    await client.post("/api/v1/projects", json={"name": "Beta Report"})

    # List all
    all_res = await client.get("/api/v1/projects")
    assert all_res.status_code == 200
    all_projects = all_res.json()
    assert len(all_projects) >= 2

    # Search by query (Project.name only)
    search_res = await client.get("/api/v1/projects?query=Alpha")
    assert search_res.status_code == 200
    search_results = search_res.json()
    assert len(search_results) == 1
    assert search_results[0]["name"] == "Alpha Project"


@pytest.mark.asyncio
async def test_dashboard_stats(client: AsyncClient) -> None:
    await client.post("/api/v1/projects", json={"name": "Stats Project 1"})
    await client.post("/api/v1/projects", json={"name": "Stats Project 2"})

    res = await client.get("/api/v1/stats")
    assert res.status_code == 200
    stats = res.json()
    assert "activeProjects" in stats
    assert "videosGenerated" in stats
    assert "emailsSent" in stats
    assert stats["activeProjects"] >= 2
