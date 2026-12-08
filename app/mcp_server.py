"""Jobsmith MCP Server（stdio）：讓外部 AI 代理直接讀寫本機 Jobsmith 網站的個人履歷、求職偏好、搜尋紀錄與投遞包。"""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, ConfigDict, Field

from app.models import Profile
from app.store import contributions as _contributions
from app.store import db as _appdb
from app.store import history as _history
from app.store import memory as _memory
from app.store import notion_jobs as _notion_jobs
from app.store import searches as _searches

mcp = MCPServer(
    "jobsmith",
    instructions=(
        "讀寫本機 Jobsmith 網站（SQLite）中的個人履歷（Profile）、求職偏好（Preferences）、"
        "職缺搜尋紀錄（Searches）、投遞包歷史（Packages）、工作貢獻庫（Contributions）"
        "與外部收集／匯入職缺（Collected / Notion Jobs，支援記錄來源如 notion、linkedin_mail、mail、threads、line、manual；"
        "匯入前可先呼叫 get_job_import_spec 查看完整欄位格式與各來源範例，或直接呼叫 import_collected_jobs）。"
    ),
)


def _merge_unique(existing: list[str], additions: list[str]) -> list[str]:
    """依序保留既有項目並追加不重複的非空字串。"""
    seen = {item.strip() for item in existing if item and item.strip()}
    merged = [item for item in existing if item and item.strip()]
    for raw in additions:
        val = raw.strip()
        if val and val not in seen:
            seen.add(val)
            merged.append(val)
    return merged


def _validate_and_save_profile(data: dict[str, Any]) -> dict[str, Any]:
    """驗證 Profile 並寫入 user_memory；若缺少 name 與 summary 則拋出 ValueError。"""
    profile = Profile(**data)
    if not (profile.name.strip() or profile.summary.strip()):
        raise ValueError("履歷至少需要填寫姓名（name）或自我介紹（summary）其中之一。")
    dumped = profile.model_dump()
    _memory.save_profile(dumped)
    return {"ok": True, "profile": dumped}


@mcp.tool()
def get_memory() -> dict[str, Any]:
    """讀取目前儲存在 Jobsmith 網站的個人履歷（profile）與個人化求職偏好（preferences）。"""
    return _memory.get_memory()


@mcp.tool()
def save_profile(
    name: str = "",
    summary: str = "",
    skills: list[str] | None = None,
    experiences: list[str] | None = None,
    education: str = "",
    years_experience: float | None = None,
    preferred_roles: list[str] | None = None,
    raw_text: str = "",
) -> dict[str, Any]:
    """完整儲存或覆寫個人履歷（Profile）到本機 Jobsmith 網站。至少須提供 name 或 summary。"""
    payload: dict[str, Any] = {
        "name": name,
        "summary": summary,
        "skills": skills or [],
        "experiences": experiences or [],
        "education": education,
        "years_experience": years_experience,
        "preferred_roles": preferred_roles or [],
        "raw_text": raw_text,
    }
    return _validate_and_save_profile(payload)


@mcp.tool()
def update_profile(
    name: str | None = None,
    summary: str | None = None,
    skills: list[str] | None = None,
    append_skills: list[str] | None = None,
    experiences: list[str] | None = None,
    append_experiences: list[str] | None = None,
    education: str | None = None,
    years_experience: float | None = None,
    preferred_roles: list[str] | None = None,
    append_preferred_roles: list[str] | None = None,
    raw_text: str | None = None,
) -> dict[str, Any]:
    """局部更新既有的個人履歷（Profile）；未傳入的欄位會保留原值，並支援 append_* 追加項目。"""
    current = _memory.get_memory().get("profile") or {}
    merged = dict(current)

    scalar_updates = {
        "name": name,
        "summary": summary,
        "education": education,
        "years_experience": years_experience,
        "raw_text": raw_text,
    }
    for key, value in scalar_updates.items():
        if value is not None:
            merged[key] = value

    list_updates = (
        ("skills", skills, append_skills),
        ("experiences", experiences, append_experiences),
        ("preferred_roles", preferred_roles, append_preferred_roles),
    )
    for key, replace_val, append_val in list_updates:
        base = list(replace_val) if replace_val is not None else list(merged.get(key) or [])
        if append_val:
            base = _merge_unique(base, append_val)
        merged[key] = base

    return _validate_and_save_profile(merged)


@mcp.tool()
def clear_profile() -> dict[str, Any]:
    """清除目前已儲存的個人履歷（保留個人化偏好）。"""
    _memory.clear_profile()
    return {"ok": True}


@mcp.tool()
def save_preferences(
    target_titles: list[str] | None = None,
    seniority: str | None = None,
    tone: str | None = None,
    emphasize_skills: list[str] | None = None,
    merge: bool = True,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """儲存或更新個人化求職偏好（目標職稱、年資層級、語氣、想強調的技能）。預設與既有偏好合併。"""
    prefs: dict[str, Any] = dict(_memory.get_memory().get("preferences") or {}) if merge else {}
    updates = {
        "target_titles": target_titles,
        "seniority": seniority,
        "tone": tone,
        "emphasize_skills": emphasize_skills,
    }
    for key, value in updates.items():
        if value is not None:
            prefs[key] = value
    if extra:
        prefs.update(extra)
    _memory.save_preferences(prefs)
    return {"ok": True, "preferences": prefs}


@mcp.tool()
def list_searches() -> list[dict[str, Any]]:
    """列出 Jobsmith 中已儲存的職缺搜尋紀錄摘要。"""
    return _searches.list_searches()


@mcp.tool()
def get_search(search_id: int) -> dict[str, Any]:
    """依 search_id 讀取單筆職缺搜尋紀錄完整內容。"""
    record = _searches.get_search(search_id)
    if record is None:
        return {"ok": False, "error": f"找不到 search_id={search_id} 的搜尋紀錄。"}
    return {"ok": True, "search": record}


@mcp.tool()
def save_search(
    label: str,
    jobs: list[dict[str, Any]] | None = None,
    company_jobs: list[dict[str, Any]] | None = None,
    search_mode: str = "local",
    include_profile: bool = True,
) -> dict[str, Any]:
    """儲存一筆職缺搜尋紀錄到 Jobsmith 網站的「搜尋紀錄」。"""
    profile = _memory.get_memory().get("profile") if include_profile else None
    payload: dict[str, Any] = {
        "jobs": jobs or [],
        "companyJobs": company_jobs or [],
        "searchMode": "local" if search_mode == "local" else "ai",
    }
    sid = _searches.save_search(label=label, profile=profile, payload=payload)
    return {"ok": True, "id": sid}


@mcp.tool()
def delete_search(search_id: int) -> dict[str, Any]:
    """依 search_id 刪除一筆職缺搜尋紀錄。"""
    _searches.delete_search(search_id)
    return {"ok": True, "id": search_id}


@mcp.tool()
def list_packages() -> list[dict[str, Any]]:
    """列出 Jobsmith「我的投遞包」中的所有投遞包紀錄摘要。"""
    return _history.list_packages()


@mcp.tool()
def get_package(package_id: int) -> dict[str, Any]:
    """依 package_id 讀取單筆投遞包完整內容。"""
    pkg = _history.get_package(package_id)
    if pkg is None:
        return {"ok": False, "error": f"找不到 package_id={package_id} 的投遞包。"}
    return {"ok": True, "package": pkg}


@mcp.tool()
def save_package(
    job_title: str,
    company: str = "",
    match_score: int = 0,
    jd_text: str = "",
    tailored_resume: dict[str, Any] | None = None,
    cover_letter: dict[str, Any] | None = None,
    interview_kit: dict[str, Any] | None = None,
    company_brief: dict[str, Any] | None = None,
    match_report: dict[str, Any] | None = None,
    approved: bool = False,
) -> dict[str, Any]:
    """儲存一筆投遞包紀錄到 Jobsmith 網站的「我的投遞包」。"""
    profile = _memory.get_memory().get("profile")
    effective_match = match_report if match_report is not None else {"score": match_score}
    final_state: dict[str, Any] = {
        "parsed_job": {"title": job_title, "company": company},
        "match_report": effective_match,
        "jd_text": jd_text,
        "profile": profile,
        "company_brief": company_brief,
        "tailored_resume": tailored_resume,
        "cover_letter": cover_letter,
        "interview_kit": interview_kit,
        "approved": approved,
    }
    pid = _history.save_package(final_state)
    return {"ok": True, "id": pid}


@mcp.tool()
def approve_package(package_id: int, approved: bool = True) -> dict[str, Any]:
    """更新指定投遞包的核可狀態（核可 / 取消核可）。"""
    if _history.get_package(package_id) is None:
        return {"ok": False, "error": f"找不到 package_id={package_id} 的投遞包。"}
    _history.set_approved(package_id, approved)
    return {"ok": True, "id": package_id, "approved": approved}


@mcp.tool()
def delete_package(package_id: int) -> dict[str, Any]:
    """依 package_id 刪除一筆投遞包紀錄。"""
    _history.delete_package(package_id)
    return {"ok": True, "id": package_id}


@mcp.tool()
def list_contributions(
    company: str | None = None,
    min_value: int | None = None,
    senior_only: bool = False,
) -> dict[str, Any]:
    """列出工作貢獻庫（依價值 5→1 排序），可依公司、最低價值分數或是否為 Senior 敘事案例篩選。"""
    rows = _contributions.list_contributions()
    if company and company.strip():
        target = company.strip().casefold()
        rows = [r for r in rows if (r.get("company") or "").strip().casefold() == target]
    if min_value is not None:
        rows = [r for r in rows if int(r.get("value") or 0) >= min_value]
    if senior_only:
        rows = [r for r in rows if r.get("senior_story")]
    return {"contributions": rows, "total": len(rows)}


@mcp.tool()
def get_contribution(contribution_id: int) -> dict[str, Any]:
    """依 contribution_id 讀取單筆工作貢獻詳情（含 Impact 與 Senior 面試素材）。"""
    item = _contributions.get_contribution(contribution_id)
    if item is None:
        return {"ok": False, "error": f"找不到 contribution_id={contribution_id} 的工作貢獻。"}
    return {"ok": True, "contribution": item}


@mcp.tool()
def save_contribution(
    company: str,
    title: str,
    role: str = "",
    project: str = "",
    value: int = 3,
    senior_story: bool = False,
    impact: str = "",
    categories: list[str] | None = None,
    skills: list[str] | None = None,
    issue_url: str = "",
    story: dict[str, Any] | None = None,
    contribution_id: int | None = None,
) -> dict[str, Any]:
    """新增或更新單筆工作貢獻（value 為 1–5 價值評分；story 可含 summary、hooks、qa）。"""
    payload: dict[str, Any] = {
        "company": company,
        "role": role,
        "project": project,
        "value": value,
        "senior_story": senior_story,
        "title": title,
        "impact": impact,
        "categories": categories or [],
        "skills": skills or [],
        "issue_url": issue_url,
        "story": story,
    }
    if contribution_id is not None:
        updated = _contributions.update_contribution(contribution_id, payload)
        if updated is None:
            return {"ok": False, "error": f"找不到 contribution_id={contribution_id} 的工作貢獻。"}
        return {"ok": True, "contribution": updated}
    created = _contributions.create_contribution(payload)
    return {"ok": True, "contribution": created}


@mcp.tool()
def import_contributions(items: list[dict[str, Any]]) -> dict[str, Any]:
    """批次匯入多筆工作經歷／貢獻到 Jobsmith 工作貢獻庫（依 company + title 自動 upsert 去重）。

    每筆 item 建議包含：company（必填）、title（必填）、value（1–5 整數，預設 3）、
    role、project、senior_story（bool）、impact、categories（字串陣列）、skills（字串陣列）、
    issue_url，以及選填的 story（{summary: str, hooks: list[str], qa: str}）。
    """
    if not items:
        return {"ok": True, "inserted": 0, "updated": 0, "total": len(_contributions.list_contributions())}
    result = _contributions.import_contributions(items)
    return {
        "ok": True,
        **result,
        "total": len(_contributions.list_contributions()),
    }


@mcp.tool()
def delete_contribution(contribution_id: int) -> dict[str, Any]:
    """依 contribution_id 刪除一筆工作貢獻。"""
    deleted = _contributions.delete_contribution(contribution_id)
    if not deleted:
        return {"ok": False, "error": f"找不到 contribution_id={contribution_id} 的工作貢獻。"}
    return {"ok": True, "id": contribution_id}


class ImportedJobInput(BaseModel):
    """外部收集／匯入職缺的標準單筆資料格式（自動產生 JSON Schema 供 AI Agent 對齊欄位）。"""

    model_config = ConfigDict(extra="ignore")

    title: str = Field(
        ...,
        description="必填。職缺名稱（例如 'Senior Backend Engineer' 或 'Google｜Software Engineer III'）。",
    )
    company: str = Field(
        "",
        description="公司名稱（例如 'Google'）。若留空且 title 為 '公司｜職稱' 格式，系統會自動拆出公司名稱。",
    )
    source: str = Field(
        "",
        description=(
            "職缺收集來源代碼。建議標準值："
            "'notion'（Notion 職缺資料庫）、"
            "'linkedin_mail'（Gmail 收到的 LinkedIn 職缺推薦信 / Job Alert）、"
            "'mail'（一般 Email / Gmail 獵頭信或轉寄職缺）、"
            "'threads'（Threads 徵才／內推貼文）、"
            "'line'（LINE 群組／社群分享職缺）、"
            "'manual'（手動整理或口頭內推）。"
            "亦支援任意自訂英文小寫代碼（如 'discord'、'telegram'、'slack'）。"
        ),
    )
    source_url: str = Field(
        "",
        description=(
            "收集來源的原始記錄網址或唯一 URI（例如 Notion 頁面 URL、Threads 貼文網址、Gmail 信件連結或 gmail://<message_id>）。"
            "重複匯入時會優先依 source_url 去重並更新既有紀錄（upsert）。"
        ),
    )
    source_note: str = Field(
        "",
        description=(
            "來源補充說明，方便追溯出處（例如 'Gmail LinkedIn Job Alert 2026-12-08'、"
            "'LINE 社群：台灣後端工程師群'、'Threads @recruiter 內推貼文'）。"
        ),
    )
    opened_at: str = Field(
        "",
        description=(
            "職缺開啟或收集發現日期，格式為 YYYY-MM-DD（例如 '2026-12-08'；"
            "對應 Notion Date Found、收到信件日期或貼文發布日），供介面計算距今天數判斷是否為近期職缺。"
        ),
    )
    jd_url: str = Field(
        "",
        description=(
            "外部真實應徵／原始 JD 網址（例如 LinkedIn jobs/view URL、公司官網 careers URL、104/Cake 網址）。"
            "前端展開卡片時可藉由此網址抓取完整結構化 JD。"
        ),
    )
    jd_text: str = Field(
        "",
        description=(
            "職缺全文或原始貼文／信件徵才內文。"
            "若來源為 LINE 群組純文字訊息、Threads 貼文或 Email 內文且無公開 jd_url，請務必填入此欄位，以便直接產生客製化投遞包。"
        ),
    )
    location: str = Field("", description="工作地點（例如 '台北，台灣'、'Taipei'、'Singapore / Remote'）。")
    remote_policy: str = Field(
        "Unknown",
        description="遠端與工作型態。建議值：'Remote'、'Hybrid'、'On-site'、'Unknown'。",
    )
    salary: str = Field("", description="薪資範圍描述（例如 'NT$ 2.2M - 3.0M / 年'、'US$120k–160k'，未知留空）。")
    priority: str = Field("Medium", description="優先級。建議值：'High'、'Medium'、'Low'。")
    application_status: str = Field(
        "Researching",
        description=(
            "求職追蹤狀態。建議值：'Researching'、'Interested'、'Preparing'、'Applied'、"
            "'Recruiter Screen'、'Interview'、'Offer'、'Rejected'、'Withdrawn'、'Archived'。"
        ),
    )
    skill_match: float | None = Field(
        None,
        description="技能匹配評分（0–10 浮點數，例如 8.8；尚未評估可傳 null）。",
    )
    experience_match: float | None = Field(
        None,
        description="經歷匹配評分（0–10 浮點數，例如 8.4；尚未評估可傳 null）。",
    )
    target_career_path: list[str] = Field(
        default_factory=list,
        description="目標職涯方向標籤陣列（例如 ['Senior Backend', 'Platform', 'AI Workflow']）。",
    )
    career_capital: list[str] = Field(
        default_factory=list,
        description="可累積的職涯資本標籤陣列（例如 ['Distributed Systems', 'Reliability', 'AI Engineering']）。",
    )
    transferable_experience: str = Field(
        "",
        description="候選人可轉移至該職缺的既有經驗亮點，或推薦信／貼文摘要重點。",
    )
    experience_gap: str = Field("", description="經歷落差或年資／職級／工作簽證等硬性條件待確認事項。")
    knowledge_gap: str = Field("", description="資訊缺口或待查證問題（例如 '貼文未附完整 JD'、'需確認薪資範圍'）。")
    career_increment: str = Field("", description="職涯增量與整體評估備註。")
    company_summary: str = Field("", description="來源附帶的公司業務或團隊簡介（選填）。")
    notion_url: str = Field(
        "",
        description="向下相容欄位：若來源為 Notion，可填 Notion 頁面網址（等同於 source='notion' 時的 source_url）。",
    )


def _dump_job_items(items: list[ImportedJobInput | dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, BaseModel):
            normalized.append(item.model_dump(exclude_unset=True))
        elif isinstance(item, dict):
            normalized.append(dict(item))
        else:
            raise ValueError("Each job item must be an object/dict")
    return normalized


@mcp.tool()
def get_job_import_spec() -> dict[str, Any]:
    """取得外部職缺匯入 Jobsmith 的完整格式規範、支援來源代碼（Notion / Mail / Threads / LINE 等）與各來源 JSON 範例。

    建議 AI Agent 在從 Notion、Gmail（LinkedIn 推薦信／獵頭信）、Threads 貼文或 LINE 群組訊息整理職缺並匯入前，
    可參考此規範對齊欄位名稱、日期格式（YYYY-MM-DD）與去重規則。
    """
    return {
        "target_tool": "import_collected_jobs",
        "supported_sources": _notion_jobs.KNOWN_SOURCES,
        "custom_source_allowed": True,
        "date_format": "YYYY-MM-DD（填入 opened_at，用於前端判斷是否為近 7/14/30 天內開啟的近期職缺）",
        "dedup_upsert_rules": [
            "1. 若提供 source_url（或 notion_url），優先以該網址比對既有紀錄並更新（upsert）。",
            "2. 若無 source_url，則以大小寫無關的 (company, title) 配對更新，避免重複建立卡片。",
            "3. 同公司多筆不同職缺會自動共用 SQLite 內保存 30 天的 AI 公司情報快取。",
        ],
        "examples": {
            "notion": {
                "title": "Google｜Software Engineer III, Emergent AI Infrastructure",
                "company": "Google",
                "source": "notion",
                "source_url": "https://app.notion.com/p/42146944c4ff8142b7edd790bad93e0a",
                "source_note": "Notion Job Opportunities｜LinkedIn Job Radar 匯整",
                "opened_at": "2026-12-08",
                "jd_url": "https://www.linkedin.com/jobs/view/4492804454/",
                "location": "Taipei",
                "remote_policy": "On-site",
                "priority": "Medium",
                "application_status": "Researching",
                "skill_match": 8.0,
                "experience_match": 7.0,
                "target_career_path": ["Cloud / Infrastructure", "Platform"],
                "career_capital": ["Infrastructure", "Reliability"],
                "transferable_experience": "Kubernetes, GCP, CI 與系統整合經驗。",
                "experience_gap": "大規模 GPU/TPU cluster 維運經驗待補充。",
            },
            "linkedin_mail": {
                "title": "Senior Backend Engineer",
                "company": "Stripe",
                "source": "linkedin_mail",
                "source_url": "gmail://msg-193a8f2c0b11",
                "source_note": "Gmail LinkedIn Job Alert 信件 (2026-12-08)",
                "opened_at": "2026-12-08",
                "jd_url": "https://www.linkedin.com/jobs/view/4500112233/",
                "location": "Singapore / Remote",
                "remote_policy": "Remote",
                "priority": "High",
                "application_status": "Interested",
            },
            "threads": {
                "title": "AI Agent Platform Engineer（團隊直招內推）",
                "company": "某台灣 AI 新創",
                "source": "threads",
                "source_url": "https://www.threads.net/@eng_lead/post/C_example123",
                "source_note": "Threads @eng_lead 團隊內推貼文",
                "opened_at": "2026-12-08",
                "location": "台北（混合辦公）",
                "remote_policy": "Hybrid",
                "salary": "年薪 200–280 萬",
                "jd_text": "我們正在找熟悉 Python、FastAPI、MCP / LLM Agent 架構的資深工程師，可私訊內推...",
                "priority": "High",
            },
            "line": {
                "title": "Staff Backend Engineer",
                "company": " FinTech 團隊",
                "source": "line",
                "source_note": "LINE 社群：TW Backend / System Design 交流群（王大明分享）",
                "opened_at": "2026-12-08",
                "location": "台北市信義區",
                "remote_policy": "Hybrid",
                "jd_text": "群組轉貼徵才：徵 Staff Backend，熟悉高併發交易系統、PostgreSQL 調優與 Kubernetes...",
            },
        },
        "item_json_schema": ImportedJobInput.model_json_schema(),
    }


@mcp.tool()
def import_collected_jobs(
    items: list[ImportedJobInput],
    default_source: str = "notion",
) -> dict[str, Any]:
    """批次匯入從外部各管道（Notion、Gmail/LinkedIn 推薦信、一般 Email、Threads、LINE 群組等）收集的職缺到 Jobsmith。

    - 每筆職缺會獨立存於「匯入職缺」頁面，不會混入「自動找職缺」結果。
    - 請為每筆資料填寫 `source`（如 'notion'、'linkedin_mail'、'mail'、'threads'、'line'）、`source_note`、`source_url`
      以及 `opened_at`（YYYY-MM-DD 職缺開啟／發現日期）；若單筆未填 `source`，則套用 `default_source`。
    - 若無公開 `jd_url`（例如 LINE 群組訊息或 Threads 貼文），請將徵才原文填入 `jd_text`。
    - 依 `source_url`（或無網址時 `company + title`）自動去重更新（upsert）。
    """
    if not items:
        return {
            "ok": True,
            "imported": 0,
            "updated": 0,
            "sources": [],
            "total": len(_notion_jobs.list_notion_jobs()),
        }
    result = _notion_jobs.import_notion_jobs(_dump_job_items(items), default_source=default_source or "notion")
    return {
        "ok": True,
        **result,
        "total": len(_notion_jobs.list_notion_jobs()),
    }


@mcp.tool()
def list_notion_jobs(
    company: str | None = None,
    application_status: str | None = None,
    source: str | None = None,
) -> dict[str, Any]:
    """列出已匯入的外部收集職缺（依開啟日期 opened_at 新→舊排序），可依來源（source：notion/linkedin_mail/mail/threads/line 等）、公司或申請狀態篩選。"""
    rows = _notion_jobs.list_notion_jobs(source=source)
    if company and company.strip():
        target = company.strip().casefold()
        rows = [r for r in rows if (r.get("company") or "").strip().casefold() == target]
    if application_status and application_status.strip():
        target_status = application_status.strip().casefold()
        rows = [r for r in rows if (r.get("application_status") or "").strip().casefold() == target_status]
    return {"jobs": rows, "total": len(rows)}


@mcp.tool()
def get_notion_job(job_id: int) -> dict[str, Any]:
    """依 job_id 讀取單筆匯入職缺詳情（含來源資訊與 30 天內已快取的公司情報）。"""
    item = _notion_jobs.get_notion_job(job_id)
    if item is None:
        return {"ok": False, "error": f"找不到 job_id={job_id} 的匯入職缺。"}
    return {"ok": True, "job": item}


@mcp.tool()
def save_notion_job(
    title: str,
    company: str = "",
    source: str = "notion",
    source_url: str = "",
    source_note: str = "",
    opened_at: str = "",
    notion_url: str = "",
    location: str = "",
    remote_policy: str = "Unknown",
    salary: str = "",
    priority: str = "Medium",
    application_status: str = "Researching",
    jd_url: str = "",
    skill_match: float | None = None,
    experience_match: float | None = None,
    target_career_path: list[str] | None = None,
    career_capital: list[str] | None = None,
    transferable_experience: str = "",
    experience_gap: str = "",
    knowledge_gap: str = "",
    career_increment: str = "",
    jd_text: str = "",
    company_summary: str = "",
    job_id: int | None = None,
) -> dict[str, Any]:
    """新增或更新單筆外部收集／匯入職缺（支援記錄 source 如 notion/linkedin_mail/mail/threads/line，以及 opened_at YYYY-MM-DD 開啟日期）。"""
    payload: dict[str, Any] = {
        "title": title,
        "company": company,
        "source": source,
        "source_url": source_url,
        "source_note": source_note,
        "opened_at": opened_at,
        "notion_url": notion_url,
        "location": location,
        "remote_policy": remote_policy,
        "salary": salary,
        "priority": priority,
        "application_status": application_status,
        "jd_url": jd_url,
        "skill_match": skill_match,
        "experience_match": experience_match,
        "target_career_path": target_career_path or [],
        "career_capital": career_capital or [],
        "transferable_experience": transferable_experience,
        "experience_gap": experience_gap,
        "knowledge_gap": knowledge_gap,
        "career_increment": career_increment,
        "jd_text": jd_text,
        "company_summary": company_summary,
    }
    if job_id is not None:
        updated = _notion_jobs.update_notion_job(job_id, payload)
        if updated is None:
            return {"ok": False, "error": f"找不到 job_id={job_id} 的匯入職缺。"}
        return {"ok": True, "job": updated}
    created = _notion_jobs.create_notion_job(payload, default_source=source or "notion")
    return {"ok": True, "job": created}


@mcp.tool()
def import_notion_jobs(items: list[ImportedJobInput]) -> dict[str, Any]:
    """批次匯入職缺到 Jobsmith（預設 source='notion'；多來源匯入建議使用 import_collected_jobs 或在單筆指定 source）。

    完整欄位格式與各來源（notion / linkedin_mail / mail / threads / line）範例可參考此工具的 ImportedJobInput JSON Schema 或呼叫 get_job_import_spec。
    """
    return import_collected_jobs(items=items, default_source="notion")


@mcp.tool()
def delete_notion_job(job_id: int) -> dict[str, Any]:
    """依 job_id 刪除一筆匯入職缺。"""
    deleted = _notion_jobs.delete_notion_job(job_id)
    if not deleted:
        return {"ok": False, "error": f"找不到 job_id={job_id} 的匯入職缺。"}
    return {"ok": True, "id": job_id}


def main() -> None:
    _appdb.init_db()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
