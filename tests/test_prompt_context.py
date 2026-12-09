import json

from app.agents.prompt_context import (
    interview_profile_context,
    profile_prompt_json,
    relevant_resume_evidence,
    select_interview_experiences,
)
from app.models import ExperienceHighlight, ParsedJob, Profile


def _job():
    return ParsedJob(
        title="Python 後端工程師",
        company="測試公司",
        required_skills=["Python", "FastAPI"],
        tech_stack=["PostgreSQL"],
    )


def test_compact_profile_excludes_repeated_raw_text():
    profile = Profile(
        name="王",
        summary="後端工程師",
        skills=["Python"],
        experiences=["開發 API"],
        raw_text="THIS_WHOLE_RAW_RESUME_SHOULD_NOT_REPEAT",
    )
    data = json.loads(profile_prompt_json(profile))

    assert "raw_text" not in data
    assert "parse_degraded" not in data
    assert "THIS_WHOLE_RAW_RESUME_SHOULD_NOT_REPEAT" not in json.dumps(data)


def test_resume_evidence_prefers_job_terms_and_quantified_results():
    raw = "\n".join([
        "個人興趣：攝影與旅行",
        "使用 Python 與 FastAPI 建立訂單 API，延遲降低 35%",
        "維護 PostgreSQL 並帶領 3 人完成資料搬遷",
        "社團活動：羽球社",
    ])
    evidence = relevant_resume_evidence(raw, _job(), max_chars=120)

    assert "Python" in evidence
    assert "35%" in evidence
    assert len(evidence) <= 120
    assert "攝影與旅行" not in evidence


def test_resume_prompt_adds_bounded_relevant_evidence():
    profile = Profile(
        name="王",
        summary="後端",
        skills=["Python"],
        experiences=["API 經驗"],
        raw_text="Python FastAPI 專案吞吐提升 40%\n完全無關內容",
    )
    data = json.loads(profile_prompt_json(profile, job=_job(), include_relevant_raw=True))

    assert "raw_text" not in data
    assert "Python FastAPI" in data["relevant_resume_evidence"]


def test_sparse_profile_keeps_small_raw_fallback():
    profile = Profile(name="王", summary="", raw_text="原始履歷內容")
    data = json.loads(profile_prompt_json(profile))
    assert data["resume_excerpt"] == "原始履歷內容"


def test_select_interview_experiences_filters_low_value_and_matches_answer():
    profile = Profile(
        name="謝忠霖",
        summary="資深後端工程師",
        skills=["PostgreSQL", "Laravel", "Docker", "GCP"],
        experience_highlights=[
            ExperienceHighlight(
                company="Synology Inc.",
                role="Software Engineer",
                title="PostgreSQL 268 萬筆 BOM 查詢瓶頸排查",
                action="改寫 JOIN 策略與候選集合",
                result_metrics="由數秒降至毫秒級",
                skills=["PostgreSQL"],
                value=5,
            ),
            ExperienceHighlight(
                company="獨立專案 Invoshot",
                role="Creator",
                title="評估 9 種 AI 發票辨識模型與 Cloud Run 非同步流程",
                action="建立評估資料集橫向測試準確率、延遲與成本",
                result_metrics="達 94.9% 準確率與 1.8 秒回應時間",
                skills=["GCP", "AI"],
                value=5,
            ),
        ],
        raw_text="VERY_LONG_RAW_RESUME_TEXT_THAT_MUST_NOT_LEAK " * 50,
    )
    contributions = [
        {
            "company": "Synology",
            "role": "Senior Engineer",
            "project": "syno_mrp",
            "value": 5,
            "senior_story": True,
            "title": "PostgreSQL 268 萬筆 BOM 查詢兩階段重寫",
            "impact": "查詢由 3,000+ ms 降至個位數 ms；16 個 golden tests 驗證零回歸",
            "skills": ["PostgreSQL", "Laravel"],
            "story": {"summary": "以 EXPLAIN (ANALYZE, BUFFERS) 找出 170 萬列中間 join 並改為兩階段查詢"},
        },
        {
            "company": "Binflux",
            "role": "Engineer",
            "project": "EMR",
            "value": 1,
            "senior_story": False,
            "title": "更新開發環境 Docker Compose 註解與啟動腳本",
            "impact": "讓新進同仁啟動順暢",
            "skills": ["Docker"],
            "story": None,
        },
    ]

    selected = select_interview_experiences(
        profile,
        contributions,
        jd_text="AI 平台工程師，需評估 LLM 模型準確率與延遲",
        question="請分享一次你如何選擇與評估 AI 模型並部署到雲端的經驗",
        answer="我會準備測試集比較幾個模型的準確率跟速度，再用 GCP 非同步處理。",
        limit=3,
    )

    titles = [c["title"] for c in selected]
    # 1★ 日常維護不應被選入
    assert all("Docker Compose 註解" not in t for t in titles)
    # 與回答及題目最契合的 Invoshot 應排第一
    assert "Invoshot" in (selected[0].get("company", "") + selected[0]["title"])
    # 同一個 BOM 查詢故事在貢獻庫與履歷 highlight 應合併去重，不重複佔名額
    assert sum(1 for t in titles if "BOM" in t) == 1

    ctx_raw = interview_profile_context(
        profile,
        contributions,
        jd_text="AI 平台工程師",
        question="請分享 AI 模型評估經驗",
        answer="我曾評估 9 種模型",
        highlight_limit=3,
    )
    assert "VERY_LONG_RAW_RESUME_TEXT_THAT_MUST_NOT_LEAK" not in ctx_raw
    ctx_data = json.loads(ctx_raw)
    assert "selected_high_value_experiences" in ctx_data


def test_select_interview_experiences_prefers_architecture_and_testing_over_single_bug_on_takeover_question():
    profile = Profile(
        name="謝忠霖",
        summary="資深後端工程師",
        skills=["PostgreSQL", "Laravel", "MCP"],
        experience_highlights=[
            ExperienceHighlight(
                company="Synology Inc.",
                role="Software Engineer",
                title="庫存 API 重構兩支重複約 80% 商業邏輯的 API",
                action="統一模組邊界與商業邏輯",
                result_metrics="SQL 查詢由 210 次降至 14 次，回應時間由 3.08 秒縮至 427 毫秒",
                skills=["Laravel", "PostgreSQL"],
                value=5,
            ),
            ExperienceHighlight(
                company="Synology Inc.",
                role="Software Engineer",
                title="MCP Gateway 整合內部商業服務支援 AI 輔助工作流",
                action="建立具權限控管、稽核與限流的 MCP Gateway",
                result_metrics="安全串接內部服務與 AI 工作流",
                skills=["MCP"],
                value=4,
            ),
        ],
    )
    contributions = [
        {
            "company": "Binflux",
            "role": "Full-Stack Engineer",
            "project": "IVF/EMR",
            "value": 5,
            "senior_story": True,
            "categories": ["功能開發", "架構重構"],
            "title": "建立跨院區醫療電子表單共用模板與自動排版架構，新表單開發時間縮短 75%",
            "impact": "新表單開發由 4 小時降至 1 小時（-75%），支援 20+ 種表單",
            "skills": ["Laravel"],
            "story": None,
        },
        {
            "company": "Binflux",
            "role": "Full-Stack Engineer",
            "project": "IVF/EMR",
            "value": 4,
            "senior_story": True,
            "categories": ["測試品質"],
            "title": "導入核心流程 E2E 自動化測試，降低多院區客製 regression 風險",
            "impact": "Cypress E2E 涵蓋核心流程並搭配可重複資料 Seeder",
            "skills": ["Laravel"],
            "story": None,
        },
        {
            "company": "Synology",
            "role": "Senior Engineer",
            "project": "syno_mrp",
            "value": 3,
            "senior_story": True,
            "categories": ["Bug修復"],
            "title": "序號匯入 10,922 筆必爆 500：Batch Insert 止血",
            "impact": "排除 PostgreSQL 65,535 參數上限錯誤",
            "skills": ["PostgreSQL"],
            "story": None,
        },
    ]

    selected = select_interview_experiences(
        profile,
        contributions,
        jd_text="全端軟體工程師，負責跨單位系統架構規劃與實作",
        question="如果要接手這份 JD 的核心系統，你會如何拆解架構與風險？",
        answer="我做過 AI 分析，依照高層次與低層次來分析目前的系統架構。在了解通盤的設計之後，再來規劃新的功能，避免與現有的架構衝突。並透過撰寫測試代碼，確保程式碼品質穩定。",
        limit=3,
    )

    titles = [c["title"] for c in selected]
    # 單點參數上限 Bug 不應擠進架構接手與測試品質題的前三名
    assert all("10,922" not in t for t in titles)
    assert any("架構" in t or "重構" in t or "E2E" in t or "MCP" in t for t in titles)
