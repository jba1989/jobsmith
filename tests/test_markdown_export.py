"""Markdown 匯出與 Notion Resume PDF Style Guide 結構測試。"""
from __future__ import annotations

from app import server as server_mod
from app.export.markdown_export import build_markdown
from app.models import TailoredResume
from tests.client import TestClient


def test_tailored_resume_backward_compatible_and_structured():
    legacy = TailoredResume(summary="資深後端工程師", bullets=["改善查詢效能"])
    assert legacy.header is None
    assert legacy.experience_sections == []

    structured = TailoredResume(
        summary="資深後端工程師",
        bullets=["CI 提速 86%"],
        header={"name": "CL Hsieh 謝忠霖", "tagline": "Senior Software Engineer | Backend", "contact": "Taiwan | a@b.c"},
        summary_paragraphs=["9 年以上經驗。"],
        skill_groups=[{"category": "Backend", "items": ["Python", "PostgreSQL"]}],
        experience_sections=[{
            "company": "Synology Inc.",
            "role": "Software Engineer",
            "period": "2021.11 – Present",
            "location": "Taiwan",
            "bullets": ["Reduced CI test feedback time by ~86%."],
        }],
        projects=[{"name": "Invoshot", "bullets": ["94.9% accuracy"]}],
        education=["National Chung Cheng University — M.S. in Physics"],
    )
    assert structured.header is not None
    assert structured.header.name == "CL Hsieh 謝忠霖"
    assert structured.skill_groups[0].category == "Backend"
    assert structured.experience_sections[0].company == "Synology Inc."


def test_build_markdown_structured_and_legacy():
    legacy_md = build_markdown({
        "job_title": "AI 工程師",
        "company": "未來智能",
        "resume": {"summary": "擅長 LLM 與 FastAPI", "bullets": ["設計 multi-agent 系統"]},
    })
    assert "# AI 工程師" in legacy_md
    assert "## SUMMARY" in legacy_md
    assert "- 設計 multi-agent 系統" in legacy_md

    structured_md = build_markdown({
        "job_title": "Senior Backend Engineer",
        "company": "OpusClip",
        "resume": {
            "header": {"name": "CL Hsieh 謝忠霖", "tagline": "Senior Software Engineer", "contact": "Taiwan | GitHub"},
            "summary_paragraphs": ["9+ years building reliable backend systems."],
            "skill_groups": [{"category": "Backend", "items": ["Python", "Go"]}],
            "experience_sections": [{
                "company": "Synology Inc.",
                "role": "Software Engineer",
                "period": "2021.11 – Present",
                "location": "Taiwan",
                "bullets": ["Eliminated a PostgreSQL query path exhausting temp disk."],
            }],
            "projects": [{"name": "Invoshot", "bullets": ["Async invoice pipeline on GCP."]}],
            "education": ["M.S. in Physics, NCCU"],
        },
        "cover_letter": {"subject": "應徵 Senior Backend", "body": "您好，附上我的履歷。"},
    })
    for expected in (
        "# CL Hsieh 謝忠霖",
        "## SUMMARY",
        "## CORE SKILLS",
        "- **Backend:** Python, Go",
        "## PROFESSIONAL EXPERIENCE",
        "### Synology Inc. — Software Engineer",
        "## SELECTED PROJECT",
        "## EDUCATION",
        "## COVER LETTER",
    ):
        assert expected in structured_md


def test_export_markdown_endpoint():
    client = TestClient(server_mod.app)
    resp = client.post(
        "/api/export/markdown",
        json={
            "job_title": "Backend Engineer",
            "company": "Acme",
            "resume": {"summary": "Python 後端", "bullets": ["SQL 優化"]},
        },
    )
    assert resp.status_code == 200
    assert "text/markdown" in resp.headers["content-type"]
    assert 'filename="CL-Resume.md"' in resp.headers.get("content-disposition", "")
    assert "# Backend Engineer" in resp.text
