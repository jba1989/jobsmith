"""A4 PDF 履歷匯出單元測試（Notion Resume PDF Style Guide）。"""
from __future__ import annotations

from io import BytesIO

from pypdf import PdfReader

from app import server as server_mod
from app.export.pdf_export import build_resume_pdf
from tests.client import TestClient


def test_build_resume_pdf_a4_and_structured_content():
    data = build_resume_pdf({
        "job_title": "Senior Backend Engineer",
        "company": "OpusClip",
        "resume": {
            "header": {
                "name": "CL Hsieh 謝忠霖",
                "tagline": "Senior Software Engineer | Backend & Platform",
                "contact": "Taiwan | jba1989@gmail.com | github.com/jba1989",
            },
            "summary_paragraphs": ["具備 9 年以上後端與分散式系統開發經驗。"],
            "skill_groups": [{"category": "Backend & APIs", "items": ["Python", "Go", "PostgreSQL"]}],
            "experience_sections": [{
                "company": "Synology Inc.",
                "role": "Software Engineer",
                "period": "2021.11 – Present",
                "location": "Taiwan",
                "bullets": ["Reduced CI test feedback time by ~86% from 1,120.8s to 161.5s."],
            }],
            "projects": [{"name": "Invoshot", "bullets": ["94.9% accuracy on evaluation set."]}],
            "education": ["國立中正大學 物理學系 碩士 (2012–2014)"],
        },
    })
    assert data[:4] == b"%PDF"

    reader = PdfReader(BytesIO(data))
    assert len(reader.pages) >= 1
    box = reader.pages[0].mediabox
    assert abs(float(box.width) - 595.27) < 2.0
    assert abs(float(box.height) - 841.89) < 2.0

    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    for expected in (
        "CL Hsieh",
        "SUMMARY",
        "CORE SKILLS",
        "Backend & APIs",
        "PROFESSIONAL EXPERIENCE",
        "Synology Inc.",
        "SELECTED PROJECT",
        "EDUCATION",
    ):
        assert expected in text
    assert "localhost" not in text.lower()


def test_build_resume_pdf_legacy_fallback():
    data = build_resume_pdf({
        "job_title": "AI 工程師",
        "company": "未來智能",
        "resume": {"summary": "擅長 LLM 與 FastAPI", "bullets": ["建立 multi-agent 流程"]},
    })
    assert data[:4] == b"%PDF"
    reader = PdfReader(BytesIO(data))
    text = reader.pages[0].extract_text() or ""
    assert "SUMMARY" in text
    assert "HIGHLIGHTS" in text


def test_export_pdf_endpoint():
    client = TestClient(server_mod.app)
    resp = client.post(
        "/api/export/pdf",
        json={
            "job_title": "Backend Engineer",
            "company": "Acme",
            "resume": {"summary": "Python 後端", "bullets": ["SQL 優化"]},
        },
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert 'filename="CL-Resume.pdf"' in resp.headers.get("content-disposition", "")
    assert resp.content[:4] == b"%PDF"
