import time

from tests.client import TestClient

from app import server
from app.intake import jd_fetch
from app.models import CompanyBrief
from app.store import db, job_cache


def test_job_cache_roundtrip_and_ttl(tmp_path, monkeypatch):
    monkeypatch.setenv("COPILOT_APP_DB", str(tmp_path / "cache.sqlite"))
    monkeypatch.setattr(db, "_conn", None)
    db.init_db()

    job_cache.save_cached_job(
        "https://www.104.com.tw/job/abc123",
        source="104",
        title="Backend Engineer",
        company="TestCorp",
        jd_text="Build APIs with FastAPI and SQLite.",
        company_info={"industry": "SaaS", "description": "Cloud platform"},
    )
    hit = job_cache.get_cached_job("https://www.104.com.tw/job/abc123")
    assert hit is not None
    assert hit["title"] == "Backend Engineer"
    assert hit["company_info"]["industry"] == "SaaS"

    # Expired TTL should miss
    monkeypatch.setattr(time, "time", lambda: hit["fetched_at"] + 90000)
    assert job_cache.get_cached_job("https://www.104.com.tw/job/abc123", ttl_seconds=86400) is None


def test_jd_fetch_endpoint_uses_cache_and_shares_company_info(tmp_path, monkeypatch):
    monkeypatch.setenv("COPILOT_APP_DB", str(tmp_path / "server_cache.sqlite"))
    monkeypatch.setattr(db, "_conn", None)
    db.init_db()
    server._HOST_COOLDOWN.clear()

    calls = []

    def fake_fetch_jd(url: str, *, include_company: bool = True):
        calls.append((url, include_company))
        comp_info = {"industry": "AI", "description": "AI SaaS"} if include_company else None
        return jd_fetch.JDFetchResult(
            title="ML Engineer" if "job1" in url else "Backend Engineer",
            company="SharedCorp",
            text="Full job description content " * 5,
            source="104",
            company_info=comp_info,
        )

    monkeypatch.setattr(jd_fetch, "fetch_jd", fake_fetch_jd)
    client = TestClient(server.app)

    # 1. First fetch hits external and caches both job + company
    r1 = client.post("/api/jd/fetch", json={"url": "https://www.104.com.tw/job/job1", "company": "SharedCorp"})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["cached"] is False
    assert d1["company_info"]["industry"] == "AI"

    # 2. Same URL hits job cache (0 external calls)
    r2 = client.post("/api/jd/fetch", json={"url": "https://www.104.com.tw/job/job1", "company": "SharedCorp"})
    assert r2.status_code == 200
    assert r2.json()["cached"] is True
    assert len(calls) == 1

    # 3. Different job of the same company reuses company cache (include_company=False)
    r3 = client.post("/api/jd/fetch", json={"url": "https://www.104.com.tw/job/job2", "company": "SharedCorp"})
    assert r3.status_code == 200
    d3 = r3.json()
    assert calls[1] == ("https://www.104.com.tw/job/job2", False)
    assert d3["company_info"]["industry"] == "AI"


def test_jd_fetch_endpoint_rate_limit_sets_cooldown(tmp_path, monkeypatch):
    monkeypatch.setenv("COPILOT_APP_DB", str(tmp_path / "cooldown.sqlite"))
    monkeypatch.setattr(db, "_conn", None)
    db.init_db()
    server._HOST_COOLDOWN.clear()

    calls = 0

    def fake_rate_limited(url: str, *, include_company: bool = True):
        nonlocal calls
        calls += 1
        raise jd_fetch.JDFetchError("Too many requests", rate_limited=True)

    monkeypatch.setattr(jd_fetch, "fetch_jd", fake_rate_limited)
    client = TestClient(server.app)

    r1 = client.post("/api/jd/fetch", json={"url": "https://www.104.com.tw/job/lim1"})
    assert r1.status_code == 429
    assert r1.json()["rate_limited"] is True

    # Subsequent call during cooldown should short-circuit without calling fetch_jd
    r2 = client.post("/api/jd/fetch", json={"url": "https://www.104.com.tw/job/lim2"})
    assert r2.status_code == 429
    assert r2.json()["rate_limited"] is True
    assert calls == 1


def test_company_research_endpoint_caches_valid_brief(tmp_path, monkeypatch):
    monkeypatch.setenv("COPILOT_APP_DB", str(tmp_path / "research.sqlite"))
    monkeypatch.setattr(db, "_conn", None)
    db.init_db()

    calls = 0

    def fake_research(company_name: str) -> CompanyBrief:
        nonlocal calls
        calls += 1
        return CompanyBrief(
            company=company_name,
            industry="Fintech",
            culture_summary="工程文化紮實",
            data_limited=False,
        )

    import app.agents.company as company_mod
    monkeypatch.setattr(company_mod, "research_company", fake_research)
    client = TestClient(server.app)

    r1 = client.post("/api/company/research", json={"company": "PayCorp"})
    assert r1.status_code == 200
    assert r1.json()["cached"] is False
    assert r1.json()["brief"]["industry"] == "Fintech"

    r2 = client.post("/api/company/research", json={"company": "paycorp"})
    assert r2.status_code == 200
    assert r2.json()["cached"] is True
    assert calls == 1
