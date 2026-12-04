"""Jobsmith MCP Server（stdio）：讓外部 AI 代理直接讀寫本機 Jobsmith 網站的個人履歷、求職偏好、搜尋紀錄與投遞包。"""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from app.models import Profile
from app.store import db as _appdb
from app.store import history as _history
from app.store import memory as _memory
from app.store import searches as _searches

mcp = MCPServer(
    "jobsmith",
    instructions=(
        "讀寫本機 Jobsmith 網站（SQLite）中的個人履歷（Profile）、求職偏好（Preferences）、"
        "職缺搜尋紀錄（Searches）與投遞包歷史（Packages）。"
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


def main() -> None:
    _appdb.init_db()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
