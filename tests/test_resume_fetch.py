import json

import pytest

from app.intake import resume_fetch as rf


def test_fetch_resume_rejects_invalid_scheme_and_unsupported_host():
    with pytest.raises(rf.ResumeFetchError, match="有效的履歷網址"):
        rf.fetch_resume_from_url("ftp://cake.me/me/alice")

    with pytest.raises(rf.ResumeFetchError, match="僅支援 Cake"):
        rf.fetch_resume_from_url("https://example.com/resume")


def test_fetch_resume_rejects_cake_job_url():
    with pytest.raises(rf.ResumeFetchError, match="個人履歷網址"):
        rf.fetch_resume_from_url("https://www.cake.me/companies/acme/jobs/backend-engineer")


def test_fetch_cake_resume_from_next_data(monkeypatch):
    payload = {
        "props": {
            "pageProps": {
                "profile": {
                    "name": "林小華",
                    "headline": "資深後端工程師",
                    "location": "Taipei, Taiwan",
                    "about": "專注於分散式系統與 Python 微服務架構，具備六年開發經驗。",
                    "experiences": [
                        {
                            "title": "Senior Backend Engineer",
                            "company": {"name": "Acme Tech"},
                            "startDate": "2022-01",
                            "isCurrent": True,
                            "description": "<p>主導 FastAPI 與 PostgreSQL 高併發服務重構。</p>",
                        }
                    ],
                    "educations": [
                        {
                            "school": "國立台灣大學",
                            "degree": "碩士",
                            "major": "資訊工程學系",
                            "startDate": "2017",
                            "endDate": "2019",
                        }
                    ],
                    "skills": [{"name": "Python"}, {"name": "FastAPI"}, {"name": "Docker"}],
                }
            }
        }
    }
    html = f'<html><head><script id="__NEXT_DATA__" type="application/json">{json.dumps(payload)}</script></head><body></body></html>'
    monkeypatch.setattr(rf, "_read_html", lambda url, site_label: html)

    res = rf.fetch_resume_from_url("https://www.cake.me/me/xiaohua-lin")
    assert res.source == "cake"
    assert res.candidate_name == "林小華"
    assert res.headline == "資深後端工程師"
    assert "Senior Backend Engineer @ Acme Tech (2022-01 – 至今)" in res.text
    assert "FastAPI 與 PostgreSQL" in res.text
    assert "國立台灣大學 / 碩士 / 資訊工程學系" in res.text
    assert "Python、FastAPI、Docker" in res.text


def test_fetch_cake_private_profile_raises(monkeypatch):
    html = "<html><body><main>This profile is private. Sign in to view.</main></body></html>"
    monkeypatch.setattr(rf, "_read_html", lambda url, site_label: html)

    with pytest.raises(rf.ResumeFetchError, match="不公開或需登入") as exc_info:
        rf.fetch_resume_from_url("https://www.cake.me/me/private-user")
    assert exc_info.value.auth_required is True


def test_fetch_cake_resume_prefers_full_dom_over_truncated_next_data(monkeypatch):
    payload = {
        "props": {
            "pageProps": {
                "initialState": {
                    "resume": {
                        "displayedEntities": {
                            "jba1989": {
                                "resume": {
                                    "name": "My Cake Resume",
                                    "description": "CL Hsieh Senior Full-Stack Engineer ... Senior f...",
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    dom_body = (
        "CL Hsieh (謝忠霖)\nSenior Full-Stack Engineer | AI & Automation\n"
        "Professional Summary\n"
        "Senior full-stack engineer with 10 years of experience in software development, "
        "system integration, performance optimization, and workflow automation.\n"
        "Work Experience\nSenior Software Engineer at Example Corp (2020 - Present)\n"
        "Powered By"
    )
    html = (
        f'<html><head><script id="__NEXT_DATA__" type="application/json">{json.dumps(payload)}</script></head>'
        f"<body><main>{dom_body}</main></body></html>"
    )
    monkeypatch.setattr(rf, "_read_html", lambda url, site_label: html)

    res = rf.fetch_resume_from_url("https://www.cake.me/resumes/jba1989")
    assert res.source == "cake"
    assert "Senior Software Engineer at Example Corp" in res.text
    assert "Powered By" not in res.text


def test_fetch_linkedin_rejects_non_profile_url():
    with pytest.raises(rf.ResumeFetchError, match="個人檔案網址"):
        rf.fetch_resume_from_url("https://www.linkedin.com/jobs/view/123456")


def test_fetch_linkedin_json_ld_person(monkeypatch):
    ld = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": "Alice Chen",
        "jobTitle": "Staff Software Engineer",
        "description": "Building cloud-native data pipelines and LLM applications in Python and Go.",
        "worksFor": [{"@type": "Organization", "name": "CloudCorp"}],
        "alumniOf": [{"@type": "EducationalOrganization", "name": "National Chiao Tung University"}],
        "knowsAbout": ["Python", "Go", "Kubernetes"],
    }
    html = f'<html><head><script type="application/ld+json">{json.dumps(ld)}</script></head><body></body></html>'
    monkeypatch.setattr(rf, "_read_html", lambda url, site_label: html)

    res = rf.fetch_resume_from_url("https://www.linkedin.com/in/alice-chen/")
    assert res.source == "linkedin"
    assert res.candidate_name == "Alice Chen"
    assert res.headline == "Staff Software Engineer"
    assert "Staff Software Engineer @ CloudCorp" in res.text
    assert "Python、Go、Kubernetes" in res.text


def test_fetch_linkedin_authwall_guides_pdf_export(monkeypatch):
    html = '<html><body><form class="authwall-join-form">Sign in to LinkedIn</form></body></html>'
    monkeypatch.setattr(rf, "_read_html", lambda url, site_label: html)

    with pytest.raises(rf.ResumeFetchError, match="Save to PDF") as exc_info:
        rf.fetch_resume_from_url("https://www.linkedin.com/in/blocked-user")
    assert exc_info.value.auth_required is True


def test_resume_fetch_and_preview_endpoints(monkeypatch):
    from tests.client import TestClient
    from app import server

    monkeypatch.setattr(
        rf,
        "fetch_resume_from_url",
        lambda url: rf.ResumeFetchResult(
            source="cake",
            url=url,
            text="林小華\nPython 後端工程師\n5 年 FastAPI 與 Kubernetes 開發經驗",
            candidate_name="林小華",
            headline="Python 後端工程師",
        ),
    )

    client = TestClient(server.app)

    resp = client.post("/api/resume/fetch", json={"url": "https://www.cake.me/me/xiaohua"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["source"] == "cake"
    assert "FastAPI" in body["text"]

    preview_resp = client.post(
        "/api/resume/preview",
        data={"resume_url": "https://www.cake.me/me/xiaohua"},
    )
    assert preview_resp.status_code == 200, preview_resp.text
    assert preview_resp.json()["profile"]["name"] == "林小華"

    md_resp = client.post(
        "/api/resume/preview",
        files={"file": ("resume.md", "# 王小明\nPython 後端工程師\n3 年 FastAPI 經驗".encode("utf-8"), "text/markdown")},
    )
    assert md_resp.status_code == 200
    assert md_resp.json()["profile"]["name"] == "王小明"
