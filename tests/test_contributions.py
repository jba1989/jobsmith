from app.store import contributions
from tests.client import TestClient
from app.server import app


def test_contributions_store_crud_and_sorting():
    contributions.delete_all_contributions()
    low = contributions.create_contribution({
        "company": "Synology",
        "project": "syno_mrp",
        "value": 2,
        "title": "路由正整數驗證",
        "categories": ["漏洞修補"],
        "skills": ["Laravel"],
    })
    high = contributions.create_contribution({
        "company": "Synology",
        "project": "syno_mrp",
        "value": 5,
        "senior_story": True,
        "title": "BOM 查詢兩階段重寫",
        "impact": "從 3000ms 降至個位數 ms",
        "categories": ["效能優化"],
        "skills": ["PostgreSQL"],
        "story": {
            "summary": "先用索引縮範圍，再 JOIN 描述資料。",
            "hooks": ["OR -> UNION 反而更糟"],
            "qa": "LEFT JOIN + GROUP BY 導致 materialize",
        },
    })
    clamped = contributions.create_contribution({
        "company": "Binflux",
        "value": 99,
        "title": "高併發調校",
    })
    assert clamped["value"] == 5

    rows = contributions.list_contributions()
    assert [r["id"] for r in rows[:3]] == [clamped["id"], high["id"], low["id"]]
    assert rows[1]["story"]["hooks"] == ["OR -> UNION 反而更糟"]

    updated = contributions.update_contribution(low["id"], {
        "company": "Synology",
        "value": 4,
        "title": "路由正整數驗證（更新）",
    })
    assert updated is not None
    assert updated["value"] == 4

    assert contributions.delete_contribution(low["id"]) is True
    assert contributions.get_contribution(low["id"]) is None
    contributions.delete_all_contributions()


def test_contributions_api_and_import():
    contributions.delete_all_contributions()
    client = TestClient(app)

    res = client.post("/api/contributions", json={
        "company": "Synology",
        "project": "syno_mrp",
        "value": 5,
        "senior_story": True,
        "title": "modelInventory 雙胞胎 API 重構",
        "impact": "消除 80% 重複邏輯",
        "categories": ["效能優化", "架構重構"],
        "skills": ["PHP", "Laravel"],
    })
    assert res.status_code == 200
    created = res.json()["contribution"]
    assert created["value"] == 5

    # Upsert via import
    imp = client.post("/api/contributions/import", json={
        "items": [
            {
                "company": "Synology",
                "value": 5,
                "title": "modelInventory 雙胞胎 API 重構",
                "impact": "消除 80% 重複邏輯並移除 108 次遠端往返",
            },
            {
                "company": "Binflux",
                "value": 3,
                "title": "Webhook 冪等性防護",
            },
        ]
    })
    assert imp.status_code == 200
    assert imp.json() == {"ok": True, "inserted": 1, "updated": 1}

    listing = client.get("/api/contributions")
    assert listing.status_code == 200
    items = listing.json()["contributions"]
    assert len(items) == 2
    assert items[0]["value"] == 5
    assert items[1]["value"] == 3
    contributions.delete_all_contributions()
