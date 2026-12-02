"""Jobsmith MCP Server 單元測試。"""
from __future__ import annotations

import asyncio

import pytest

from app import mcp_server
from app.store import db as _appdb
from app.store import history as _history
from app.store import memory as _memory
from app.store import searches as _searches


@pytest.fixture(autouse=True)
def _reset_store():
    _appdb.init_db()
    _memory.clear_memory()
    _searches.delete_all_searches()
    _history.delete_all_packages()
    yield
    _memory.clear_memory()
    _searches.delete_all_searches()
    _history.delete_all_packages()


def test_mcp_registers_expected_tools():
    tools = asyncio.run(mcp_server.mcp.list_tools())
    names = {t.name for t in tools}
    expected = {
        "get_memory",
        "save_profile",
        "update_profile",
        "clear_profile",
        "save_preferences",
        "list_searches",
        "get_search",
        "save_search",
        "delete_search",
        "list_packages",
        "get_package",
        "save_package",
        "approve_package",
        "delete_package",
    }
    assert expected.issubset(names)


def test_save_and_update_profile_and_clear():
    with pytest.raises(ValueError):
        mcp_server.save_profile()

    res = mcp_server.save_profile(
        name="王小明",
        summary="資深 Python 後端工程師",
        skills=["Python", "FastAPI"],
        experiences=["A 公司後端工程師 3 年"],
        education="台大資工系",
        years_experience=4.0,
        preferred_roles=["Backend Engineer"],
    )
    assert res["ok"] is True
    assert res["profile"]["name"] == "王小明"

    updated = mcp_server.update_profile(
        append_skills=["FastAPI", "SQLite", "MCP"],
        append_experiences=["B 公司 Tech Lead 1 年"],
        append_preferred_roles=["AI Engineer"],
        years_experience=4.5,
    )
    prof = updated["profile"]
    assert prof["name"] == "王小明"
    assert prof["skills"] == ["Python", "FastAPI", "SQLite", "MCP"]
    assert prof["experiences"] == ["A 公司後端工程師 3 年", "B 公司 Tech Lead 1 年"]
    assert prof["preferred_roles"] == ["Backend Engineer", "AI Engineer"]
    assert prof["years_experience"] == 4.5

    mcp_server.save_preferences(target_titles=["後端工程師"], tone="自信專業")
    mcp_server.clear_profile()
    mem = mcp_server.get_memory()
    assert mem["profile"] is None
    assert mem["preferences"]["tone"] == "自信專業"


def test_save_preferences_merge_and_replace():
    r1 = mcp_server.save_preferences(
        target_titles=["AI 工程師"],
        seniority="Senior",
        tone="自信專業",
        emphasize_skills=["Python", "LangGraph"],
    )
    assert r1["preferences"]["tone"] == "自信專業"

    r2 = mcp_server.save_preferences(tone="簡潔有力", extra={"remote_only": True})
    assert r2["preferences"]["target_titles"] == ["AI 工程師"]
    assert r2["preferences"]["seniority"] == "Senior"
    assert r2["preferences"]["tone"] == "簡潔有力"
    assert r2["preferences"]["remote_only"] is True

    r3 = mcp_server.save_preferences(tone="務實低調", merge=False)
    assert r3["preferences"] == {"tone": "務實低調"}


def test_search_crud_tools():
    saved = mcp_server.save_search(
        label="台北 AI 工程師",
        jobs=[{"title": "AI Engineer", "company": "Acme", "score": 88}],
        search_mode="local",
        include_profile=False,
    )
    sid = saved["id"]
    assert saved["ok"] is True

    items = mcp_server.list_searches()
    assert len(items) == 1
    assert items[0]["id"] == sid
    assert items[0]["search_mode"] == "local"

    detail = mcp_server.get_search(sid)
    assert detail["ok"] is True
    assert detail["search"]["label"] == "台北 AI 工程師"

    mcp_server.delete_search(sid)
    assert mcp_server.list_searches() == []
    assert mcp_server.get_search(sid)["ok"] is False


def test_package_crud_tools():
    mcp_server.save_profile(name="王小明", summary="後端工程師")
    saved = mcp_server.save_package(
        job_title="AI Engineer",
        company="FutureTech",
        match_score=91,
        jd_text="Build LLM agents",
        tailored_resume={"summary": "客製摘要", "bullets": ["經歷 1"]},
    )
    pid = saved["id"]
    assert saved["ok"] is True

    items = mcp_server.list_packages()
    assert len(items) == 1
    assert items[0]["id"] == pid
    assert items[0]["approved"] == 0

    approved = mcp_server.approve_package(pid, True)
    assert approved["ok"] is True
    assert mcp_server.get_package(pid)["package"]["approved"] == 1

    mcp_server.delete_package(pid)
    assert mcp_server.list_packages() == []
    assert mcp_server.get_package(pid)["ok"] is False
    assert mcp_server.approve_package(pid, True)["ok"] is False


def test_mcp_call_tool_protocol_dispatch():
    asyncio.run(
        mcp_server.mcp.call_tool(
            "save_profile",
            {"name": "陳小華", "summary": "Fullstack Developer", "skills": ["React", "Python"]},
        )
    )
    mem = mcp_server.get_memory()
    assert mem["profile"]["name"] == "陳小華"
    assert mem["profile"]["skills"] == ["React", "Python"]
