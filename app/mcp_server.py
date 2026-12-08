"""Jobsmith MCP Server（stdio）：讓外部 AI 代理直接讀寫本機 Jobsmith 網站的個人履歷、求職偏好、搜尋紀錄與投遞包。"""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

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
        "職缺搜尋紀錄（Searches）、投遞包歷史（Packages）、工作貢獻庫（Contributions）與 Notion 匯入職缺（Notion Jobs）。"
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


@mcp.tool()
def list_notion_jobs(
    company: str | None = None,
    application_status: str | None = None,
) -> dict[str, Any]:
    """列出已匯入的 Notion 職缺（依開啟日期 opened_at 新→舊排序），可依公司或申請狀態篩選。"""
    rows = _notion_jobs.list_notion_jobs()
    if company and company.strip():
        target = company.strip().casefold()
        rows = [r for r in rows if (r.get("company") or "").strip().casefold() == target]
    if application_status and application_status.strip():
        target_status = application_status.strip().casefold()
        rows = [r for r in rows if (r.get("application_status") or "").strip().casefold() == target_status]
    return {"jobs": rows, "total": len(rows)}


@mcp.tool()
def get_notion_job(job_id: int) -> dict[str, Any]:
    """依 job_id 讀取單筆 Notion 職缺詳情（含 30 天內已快取的公司情報）。"""
    item = _notion_jobs.get_notion_job(job_id)
    if item is None:
        return {"ok": False, "error": f"找不到 job_id={job_id} 的 Notion 職缺。"}
    return {"ok": True, "job": item}


@mcp.tool()
def save_notion_job(
    title: str,
    company: str = "",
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
    """新增或更新單筆 Notion 職缺（opened_at 為 YYYY-MM-DD 職缺開啟日期）。"""
    payload: dict[str, Any] = {
        "title": title,
        "company": company,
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
            return {"ok": False, "error": f"找不到 job_id={job_id} 的 Notion 職缺。"}
        return {"ok": True, "job": updated}
    created = _notion_jobs.create_notion_job(payload)
    return {"ok": True, "job": created}


@mcp.tool()
def import_notion_jobs(items: list[dict[str, Any]]) -> dict[str, Any]:
    """批次匯入 Notion 職缺到 Jobsmith（依 notion_url 或 company+title 自動 upsert 去重）。

    每筆 item 建議包含：title（必填）、company、opened_at（YYYY-MM-DD，對應 Notion Date Found）、
    notion_url、location、remote_policy（Remote/Hybrid/On-site/Unknown）、salary、priority、
    application_status、jd_url、skill_match、experience_match、target_career_path、career_capital、
    transferable_experience、experience_gap、knowledge_gap、career_increment、company_summary。
    """
    if not items:
        return {"ok": True, "imported": 0, "updated": 0, "total": len(_notion_jobs.list_notion_jobs())}
    result = _notion_jobs.import_notion_jobs(items)
    return {
        "ok": True,
        **result,
        "total": len(_notion_jobs.list_notion_jobs()),
    }


@mcp.tool()
def delete_notion_job(job_id: int) -> dict[str, Any]:
    """依 job_id 刪除一筆 Notion 職缺。"""
    deleted = _notion_jobs.delete_notion_job(job_id)
    if not deleted:
        return {"ok": False, "error": f"找不到 job_id={job_id} 的 Notion 職缺。"}
    return {"ok": True, "id": job_id}


def main() -> None:
    _appdb.init_db()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
