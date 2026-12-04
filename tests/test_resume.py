from app.agents import resume as resume_mod
from app.models import TailoredResume
from tests.conftest import FakeLLM


def test_tailor_resume_returns_tailored_resume(monkeypatch, demo_profile, sample_parsed_job):
    canned = TailoredResume(
        summary="三年後端 + 一年 LLM，貼合此 AI 工程師職缺",
        bullets=["用 LangChain 建 RAG 客服，工單降 25%"],
        ats_keywords_hit=["Python", "LangChain"],
        ats_keywords_missing=["LangGraph"],
    )
    monkeypatch.setattr(resume_mod, "get_llm", lambda tier: FakeLLM(canned))

    result = resume_mod.tailor_resume(sample_parsed_job, demo_profile)

    assert isinstance(result, TailoredResume)
    assert "Python" in result.ats_keywords_hit


def test_tailor_resume_uses_standard_tier(monkeypatch, demo_profile, sample_parsed_job):
    seen = {}
    canned = TailoredResume(summary="x")

    def fake_get_llm(tier):
        seen["tier"] = tier
        return FakeLLM(canned)

    monkeypatch.setattr(resume_mod, "get_llm", fake_get_llm)
    resume_mod.tailor_resume(sample_parsed_job, demo_profile)
    assert seen["tier"] == "standard"


def test_tailor_resume_includes_feedback_when_revising(monkeypatch, demo_profile, sample_parsed_job):
    captured = {}
    canned = TailoredResume(summary="改好的")

    class _CapLLM:
        def with_structured_output(self, schema):
            return self
        def invoke(self, messages):
            captured["human"] = messages[-1][1]
            return canned

    monkeypatch.setattr(resume_mod, "get_llm", lambda tier: _CapLLM())
    resume_mod.tailor_resume(sample_parsed_job, demo_profile, ["把成果量化"])
    assert "把成果量化" in captured["human"]


def test_tailor_resume_includes_matching_high_value_contributions(
    monkeypatch, demo_profile, sample_parsed_job
):
    from app.store import contributions

    contributions.delete_all_contributions()
    contributions.create_contribution({
        "company": "Synology",
        "project": "syno_mrp",
        "value": 5,
        "senior_story": True,
        "title": "Python FastAPI 非同步排程與 PostgreSQL 查詢優化",
        "impact": "延遲從 3,000ms 降至個位數 ms",
        "skills": ["Python", "PostgreSQL"],
    })
    contributions.create_contribution({
        "company": "Binflux",
        "project": "EMR",
        "value": 2,
        "title": "UI 顏色微調",
        "skills": ["CSS"],
    })

    captured = {}
    canned = TailoredResume(summary="客製結果")

    class _CapLLM:
        def with_structured_output(self, schema):
            return self
        def invoke(self, messages):
            captured["system"] = messages[0][1]
            captured["human"] = messages[-1][1]
            return canned

    monkeypatch.setattr(resume_mod, "get_llm", lambda tier: _CapLLM())
    try:
        resume_mod.tailor_resume(sample_parsed_job, demo_profile)
    finally:
        contributions.delete_all_contributions()

    assert "高價值工作貢獻庫" in captured["system"]
    assert "【候選人高價值工作貢獻庫" in captured["human"]
    assert "Python FastAPI 非同步排程與 PostgreSQL 查詢優化" in captured["human"]
    # 相關且高價值 (value=5 + Python) 應排在低相關低價值之前
    assert captured["human"].index("Python FastAPI 非同步排程與 PostgreSQL 查詢優化") < captured["human"].index("UI 顏色微調")
