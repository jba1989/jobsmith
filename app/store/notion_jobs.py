"""外部收集／匯入職缺追蹤庫：獨立保存從 Notion、Mail、Threads、LINE 群組等來源匯入的職缺，並關聯 30 天公司情報快取。"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from app.store import db, job_cache

KNOWN_SOURCES: dict[str, str] = {
    "notion": "Notion 資料庫（如 Job Opportunities｜職缺機會）",
    "linkedin_mail": "Gmail / Email 收到的 LinkedIn 職缺推薦信（Job Alert）",
    "mail": "Email / Gmail 信件（獵頭信、訂閱信或轉寄職缺）",
    "threads": "Threads 貼文（社群徵才、工程師內推）",
    "line": "LINE 群組／社群職缺分享",
    "manual": "手動新增或口頭內推",
}

_SOURCE_ALIASES: dict[str, str] = {
    "notion": "notion",
    "notion_db": "notion",
    "linkedin_mail": "linkedin_mail",
    "linkedin-mail": "linkedin_mail",
    "gmail_linkedin": "linkedin_mail",
    "linkedin_alert": "linkedin_mail",
    "linkedin_email": "linkedin_mail",
    "mail": "mail",
    "email": "mail",
    "gmail": "mail",
    "threads": "threads",
    "thread": "threads",
    "line": "line",
    "line_group": "line",
    "line-group": "line",
    "line群組": "line",
    "line社群": "line",
    "line_community": "line",
    "manual": "manual",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_source(raw: Any, *, source_url: str = "", notion_url: str = "", fallback: str = "notion") -> str:
    """正規化來源代碼；保留未知自訂來源字串以利未來擴充。"""
    cleaned = str(raw or "").strip().lower().replace(" ", "_")
    if cleaned:
        return _SOURCE_ALIASES.get(cleaned, cleaned)
    url_hint = (source_url or notion_url or "").lower()
    if "threads.net" in url_hint or "threads.com" in url_hint:
        return "threads"
    if "line.me" in url_hint:
        return "line"
    if "mail.google.com" in url_hint or url_hint.startswith("mailto:") or url_hint.startswith("gmail://"):
        return "mail"
    if "notion.so" in url_hint or "notion.com" in url_hint or notion_url:
        return "notion"
    fb = str(fallback or "notion").strip().lower()
    return _SOURCE_ALIASES.get(fb, fb or "notion")


def _str_list(raw: Any) -> list[str]:
    if isinstance(raw, str):
        raw_s = raw.strip()
        if raw_s.startswith("["):
            try:
                parsed = json.loads(raw_s)
                if isinstance(parsed, list):
                    raw = parsed
            except (TypeError, ValueError):
                pass
    if not isinstance(raw, list):
        return []
    return [str(x).strip() for x in raw if str(x).strip()]


def _opt_float(raw: Any) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        return round(float(raw), 2)
    except (TypeError, ValueError):
        return None


def _normalize_date(raw: Any) -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    if "T" in s:
        s = s.split("T", 1)[0]
    return s[:10]


def _row_to_dict(row: Any, company_briefs: dict[str, dict] | None = None) -> dict[str, Any]:
    d = dict(row)
    for json_col, target_col in (
        ("target_career_path_json", "target_career_path"),
        ("career_capital_json", "career_capital"),
    ):
        try:
            parsed = json.loads(d.pop(json_col) or "[]")
            d[target_col] = parsed if isinstance(parsed, list) else []
        except (TypeError, ValueError):
            d[target_col] = []
    notion_url = str(d.get("notion_url") or "").strip()
    source_url = str(d.get("source_url") or "").strip() or notion_url
    source = normalize_source(d.get("source"), source_url=source_url, notion_url=notion_url)
    d["source"] = source
    d["source_url"] = source_url
    d["source_note"] = str(d.get("source_note") or "").strip()
    if source == "notion" and not notion_url and source_url:
        d["notion_url"] = source_url
    if company_briefs is not None:
        key = job_cache.normalize_company_key(d.get("company") or "", "research")
        d["company_brief"] = company_briefs.get(key)
    else:
        d["company_brief"] = None
    return d


def _normalize_fields(payload: dict[str, Any], *, default_source: str = "notion") -> tuple[Any, ...]:
    title = str(payload.get("title") or "").strip()
    if not title:
        raise ValueError("title is required")
    company = str(payload.get("company") or "").strip()
    if not company and "｜" in title:
        company = title.split("｜", 1)[0].strip()
    company = company or "未分類公司"

    raw_notion_url = str(payload.get("notion_url") or "").strip()
    raw_source_url = str(payload.get("source_url") or payload.get("url") or "").strip()
    source = normalize_source(
        payload.get("source"),
        source_url=raw_source_url,
        notion_url=raw_notion_url,
        fallback=default_source,
    )
    source_url = raw_source_url or raw_notion_url
    notion_url = raw_notion_url or (source_url if source == "notion" else "")
    source_note = str(payload.get("source_note") or "").strip()

    opened_at = _normalize_date(
        payload.get("opened_at")
        or payload.get("date_found")
        or payload.get("date:Date Found:start")
    )
    location = str(payload.get("location") or "").strip()
    remote_policy = str(payload.get("remote_policy") or "Unknown").strip() or "Unknown"
    salary = str(payload.get("salary") or "").strip()
    priority = str(payload.get("priority") or "Medium").strip() or "Medium"
    application_status = str(payload.get("application_status") or "Researching").strip() or "Researching"
    jd_url = str(payload.get("jd_url") or "").strip()
    skill_match = _opt_float(payload.get("skill_match"))
    experience_match = _opt_float(payload.get("experience_match"))
    target_career_path = json.dumps(_str_list(payload.get("target_career_path")), ensure_ascii=False)
    career_capital = json.dumps(_str_list(payload.get("career_capital")), ensure_ascii=False)
    transferable_experience = str(payload.get("transferable_experience") or "").strip()
    experience_gap = str(payload.get("experience_gap") or "").strip()
    knowledge_gap = str(payload.get("knowledge_gap") or "").strip()
    career_increment = str(payload.get("career_increment") or "").strip()
    jd_text = str(payload.get("jd_text") or "").strip()
    company_summary = str(payload.get("company_summary") or "").strip()
    return (
        source,
        source_url,
        source_note,
        notion_url,
        title,
        company,
        opened_at,
        location,
        remote_policy,
        salary,
        priority,
        application_status,
        jd_url,
        skill_match,
        experience_match,
        target_career_path,
        career_capital,
        transferable_experience,
        experience_gap,
        knowledge_gap,
        career_increment,
        jd_text,
        company_summary,
    )


def list_notion_jobs(*, source: str | None = None) -> list[dict[str, Any]]:
    conn = db.get_conn()
    with db.LOCK:
        rows = conn.execute(
            "SELECT * FROM notion_jobs ORDER BY COALESCE(NULLIF(opened_at, ''), '0000-00-00') DESC, id DESC"
        ).fetchall()
    companies = [str(r["company"] or "") for r in rows]
    briefs = job_cache.get_cached_companies_map(
        companies,
        kind="research",
        ttl_seconds=job_cache.COMPANY_RESEARCH_TTL_SECONDS,
    )
    items = [_row_to_dict(r, briefs) for r in rows]
    if source and source.strip():
        target_src = normalize_source(source)
        items = [it for it in items if it.get("source") == target_src]
    return items


def get_notion_job(jid: int) -> dict[str, Any] | None:
    conn = db.get_conn()
    with db.LOCK:
        row = conn.execute("SELECT * FROM notion_jobs WHERE id=?", (jid,)).fetchone()
    if not row:
        return None
    briefs = job_cache.get_cached_companies_map(
        [str(row["company"] or "")],
        kind="research",
        ttl_seconds=job_cache.COMPANY_RESEARCH_TTL_SECONDS,
    )
    return _row_to_dict(row, briefs)


def create_notion_job(payload: dict[str, Any], *, default_source: str = "manual") -> dict[str, Any]:
    fields = _normalize_fields(payload, default_source=default_source)
    now = _now_iso()
    conn = db.get_conn()
    with db.LOCK:
        cur = conn.execute(
            "INSERT INTO notion_jobs("
            "created_at, updated_at, source, source_url, source_note, notion_url, "
            "title, company, opened_at, location, "
            "remote_policy, salary, priority, application_status, jd_url, "
            "skill_match, experience_match, target_career_path_json, career_capital_json, "
            "transferable_experience, experience_gap, knowledge_gap, career_increment, "
            "jd_text, company_summary"
            ") VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (now, now, *fields),
        )
        conn.commit()
        jid = int(cur.lastrowid)
    return get_notion_job(jid)  # type: ignore[return-value]


def update_notion_job(jid: int, payload: dict[str, Any]) -> dict[str, Any] | None:
    fields = _normalize_fields(payload)
    now = _now_iso()
    conn = db.get_conn()
    with db.LOCK:
        cur = conn.execute(
            "UPDATE notion_jobs SET "
            "updated_at=?, source=?, source_url=?, source_note=?, notion_url=?, "
            "title=?, company=?, opened_at=?, location=?, "
            "remote_policy=?, salary=?, priority=?, application_status=?, jd_url=?, "
            "skill_match=?, experience_match=?, target_career_path_json=?, career_capital_json=?, "
            "transferable_experience=?, experience_gap=?, knowledge_gap=?, career_increment=?, "
            "jd_text=?, company_summary=? "
            "WHERE id=?",
            (now, *fields, jid),
        )
        conn.commit()
        if cur.rowcount == 0:
            return None
    return get_notion_job(jid)


def delete_notion_job(jid: int) -> bool:
    conn = db.get_conn()
    with db.LOCK:
        cur = conn.execute("DELETE FROM notion_jobs WHERE id=?", (jid,))
        conn.commit()
        return cur.rowcount > 0


def delete_all_notion_jobs() -> None:
    conn = db.get_conn()
    with db.LOCK:
        conn.execute("DELETE FROM notion_jobs")
        conn.commit()


def import_notion_jobs(items: list[dict[str, Any]], *, default_source: str = "notion") -> dict[str, Any]:
    """批次匯入多來源職缺；依 source_url / notion_url（或無 url 時 company+title）自動 upsert 去重。"""
    conn = db.get_conn()
    created = 0
    updated = 0
    sources_seen: set[str] = set()
    now = _now_iso()
    with db.LOCK:
        for item in items:
            fields = _normalize_fields(item, default_source=default_source)
            source, source_url, _source_note, notion_url, title, company = fields[:6]
            sources_seen.add(source)
            existing = None
            lookup_url = source_url or notion_url
            if lookup_url:
                existing = conn.execute(
                    "SELECT id FROM notion_jobs WHERE source_url=? OR notion_url=?",
                    (lookup_url, lookup_url),
                ).fetchone()
            if existing is None:
                existing = conn.execute(
                    "SELECT id FROM notion_jobs WHERE lower(company)=lower(?) AND lower(title)=lower(?)",
                    (company, title),
                ).fetchone()
            if existing is not None:
                conn.execute(
                    "UPDATE notion_jobs SET "
                    "updated_at=?, source=?, source_url=?, source_note=?, notion_url=?, "
                    "title=?, company=?, opened_at=?, location=?, "
                    "remote_policy=?, salary=?, priority=?, application_status=?, jd_url=?, "
                    "skill_match=?, experience_match=?, target_career_path_json=?, career_capital_json=?, "
                    "transferable_experience=?, experience_gap=?, knowledge_gap=?, career_increment=?, "
                    "jd_text=?, company_summary=? "
                    "WHERE id=?",
                    (now, *fields, int(existing["id"])),
                )
                updated += 1
            else:
                conn.execute(
                    "INSERT INTO notion_jobs("
                    "created_at, updated_at, source, source_url, source_note, notion_url, "
                    "title, company, opened_at, location, "
                    "remote_policy, salary, priority, application_status, jd_url, "
                    "skill_match, experience_match, target_career_path_json, career_capital_json, "
                    "transferable_experience, experience_gap, knowledge_gap, career_increment, "
                    "jd_text, company_summary"
                    ") VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (now, now, *fields),
                )
                created += 1
        conn.commit()
    return {
        "imported": created,
        "updated": updated,
        "total": created + updated,
        "sources": sorted(sources_seen),
    }
