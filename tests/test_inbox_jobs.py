import asyncio
import time

from app import mcp_server
from app.server import app
from app.store import db, inbox_jobs, job_cache
from tests.client import TestClient


def test_inbox_jobs_store_crud_and_30d_company_cache():
    inbox_jobs.delete_all_inbox_jobs()
    j1 = inbox_jobs.create_inbox_job({
        "title": "Google｜Software Engineer III",
        "company": "Google",
        "opened_at": "2026-11-23",
        "location": "Taipei",
        "remote_policy": "On-site",
        "priority": "Medium",
        "application_status": "Researching",
        "skill_match": 8.0,
        "experience_match": 7.0,
        "target_career_path": ["Cloud / Infrastructure"],
    })
    j2 = inbox_jobs.create_inbox_job({
        "title": "Google｜Senior Platform Engineer",
        "company": "Google",
        "opened_at": "2026-12-05",
        "location": "Taipei",
        "remote_policy": "Hybrid",
        "priority": "High",
        "application_status": "Interested",
        "skill_match": 9.0,
        "experience_match": 8.5,
    })

    key = job_cache.normalize_company_key("Google", "research")
    job_cache.save_cached_company(key, "Google", {
        "company": "Google",
        "industry": "Cloud / AI",
        "size": "100,000+",
        "benefits": ["餐飲", "彈性工時"],
        "red_flags": [],
        "recent_news": [],
        "sources": [],
        "data_limited": False,
    })

    rows = inbox_jobs.list_inbox_jobs()
    assert [r["id"] for r in rows[:2]] == [j2["id"], j1["id"]]
    assert rows[0]["company_brief"]["industry"] == "Cloud / AI"
    assert rows[1]["company_brief"]["industry"] == "Cloud / AI"

    conn = db.get_conn()
    with db.LOCK:
        conn.execute(
            "UPDATE company_cache SET fetched_at=? WHERE cache_key=?",
            (time.time() - 29 * 24 * 60 * 60, key),
        )
        conn.commit()
    assert job_cache.get_cached_company(key, ttl_seconds=job_cache.COMPANY_RESEARCH_TTL_SECONDS) is not None

    with db.LOCK:
        conn.execute(
            "UPDATE company_cache SET fetched_at=? WHERE cache_key=?",
            (time.time() - 31 * 24 * 60 * 60, key),
        )
        conn.commit()
    assert job_cache.get_cached_company(key, ttl_seconds=job_cache.COMPANY_RESEARCH_TTL_SECONDS) is None
    assert inbox_jobs.get_inbox_job(j2["id"])["company_brief"] is None


def test_inbox_jobs_import_upsert_and_api():
    inbox_jobs.delete_all_inbox_jobs()
    client = TestClient(app)

    res1 = client.post("/api/inbox/import", json={
        "items": [
            {
                "title": "Appier｜Senior AI Platform Engineer",
                "company": "Appier",
                "source": "notion",
                "source_url": "https://app.notion.com/p/appier-1",
                "opened_at": "2026-12-01",
                "remote_policy": "Hybrid",
                "priority": "High",
                "application_status": "Preparing",
                "skill_match": 8.9,
                "experience_match": 8.5,
            }
        ]
    })
    assert res1.status_code == 200
    assert res1.json()["imported"] == 1

    res2 = client.post("/api/inbox/import", json={
        "items": [
            {
                "title": "Appier｜Senior AI Platform Engineer",
                "company": "Appier",
                "source": "notion",
                "source_url": "https://app.notion.com/p/appier-1",
                "opened_at": "2026-12-02",
                "remote_policy": "Remote",
                "priority": "High",
                "application_status": "Applied",
                "skill_match": 9.1,
                "experience_match": 8.8,
            }
        ]
    })
    assert res2.status_code == 200
    assert res2.json()["updated"] == 1

    listed = client.get("/api/inbox")
    assert listed.status_code == 200
    jobs = listed.json()["jobs"]
    assert len(jobs) == 1
    assert jobs[0]["opened_at"] == "2026-12-02"
    assert jobs[0]["application_status"] == "Applied"

    # 舊路徑不保留向下相容
    assert client.get("/api/notion-jobs").status_code == 404


def test_inbox_jobs_mcp_tools_and_schema_spec():
    inbox_jobs.delete_all_inbox_jobs()
    client = TestClient(app)

    spec = mcp_server.get_job_import_spec()
    assert spec["target_tool"] == "import_inbox_jobs"
    assert {"notion", "linkedin_mail", "mail", "threads", "line"}.issubset(spec["supported_sources"].keys())
    assert {"notion", "linkedin_mail", "threads", "line"}.issubset(spec["examples"].keys())
    assert "source" in spec["item_json_schema"]["properties"]
    assert "notion_url" not in spec["item_json_schema"]["properties"]

    tools = {t.name: t for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert "import_inbox_jobs" in tools
    assert "get_job_import_spec" in tools
    assert "import_notion_jobs" not in tools
    schema_defs = tools["import_inbox_jobs"].input_schema.get("$defs", {})
    assert "ImportedJobInput" in schema_defs
    item_props = schema_defs["ImportedJobInput"]["properties"]
    for field_name in ("title", "company", "source", "source_url", "source_note", "opened_at", "jd_text"):
        assert field_name in item_props
        assert item_props[field_name].get("description")

    asyncio.run(
        mcp_server.mcp.call_tool(
            "import_inbox_jobs",
            {
                "items": [
                    {
                        "title": "Senior Backend Engineer",
                        "company": "Stripe",
                        "source": "gmail_linkedin",
                        "source_url": "gmail://msg-101",
                        "source_note": "Gmail LinkedIn Job Alert 2026-12-08",
                        "opened_at": "2026-12-08",
                    },
                    {
                        "title": "AI Platform Engineer",
                        "company": "StartupX",
                        "source": "threads",
                        "source_url": "https://www.threads.net/@lead/post/123",
                        "source_note": "Threads 內推貼文",
                        "opened_at": "2026-12-07",
                        "jd_text": "徵熟悉 Python / MCP 的工程師",
                    },
                    {
                        "title": "Staff Backend",
                        "company": "FinCo",
                        "source": "LINE群組",
                        "source_note": "TW Backend 社群",
                        "opened_at": "2026-12-06",
                        "jd_text": "群組內推職缺",
                    },
                    {
                        "title": "Rust Infra Engineer",
                        "company": "EdgeLab",
                        "source": "discord",
                        "opened_at": "2026-12-05",
                    },
                ]
            },
        )
    )

    all_jobs = mcp_server.list_inbox_jobs()
    assert all_jobs["total"] == 4
    assert {j["source"] for j in all_jobs["jobs"]} == {"linkedin_mail", "threads", "line", "discord"}

    threads_only = mcp_server.list_inbox_jobs(source="threads")
    assert threads_only["total"] == 1
    assert threads_only["jobs"][0]["source_note"] == "Threads 內推貼文"

    line_api = client.get("/api/inbox?source=line_group")
    assert line_api.status_code == 200
    assert len(line_api.json()["jobs"]) == 1
    assert line_api.json()["jobs"][0]["company"] == "FinCo"
