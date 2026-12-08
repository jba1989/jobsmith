"""Notion 職缺追蹤庫：獨立保存從 Notion 匯入的職缺，並關聯 30 天公司情報快取。"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from app.store import db, job_cache


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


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
    if company_briefs is not None:
        key = job_cache.normalize_company_key(d.get("company") or "", "research")
        d["company_brief"] = company_briefs.get(key)
    else:
        d["company_brief"] = None
    return d


def _normalize_fields(payload: dict[str, Any]) -> tuple[Any, ...]:
    title = str(payload.get("title") or "").strip()
    if not title:
        raise ValueError("title is required")
    company = str(payload.get("company") or "").strip()
    if not company and "｜" in title:
        company = title.split("｜", 1)[0].strip()
    company = company or "未分類公司"
    notion_url = str(payload.get("notion_url") or payload.get("url") or "").strip()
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


def list_notion_jobs() -> list[dict[str, Any]]:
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
    return [_row_to_dict(r, briefs) for r in rows]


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


def create_notion_job(payload: dict[str, Any]) -> dict[str, Any]:
    fields = _normalize_fields(payload)
    now = _now_iso()
    conn = db.get_conn()
    with db.LOCK:
        cur = conn.execute(
            "INSERT INTO notion_jobs("
            "created_at, updated_at, notion_url, title, company, opened_at, location, "
            "remote_policy, salary, priority, application_status, jd_url, "
            "skill_match, experience_match, target_career_path_json, career_capital_json, "
            "transferable_experience, experience_gap, knowledge_gap, career_increment, "
            "jd_text, company_summary"
            ") VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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
            "updated_at=?, notion_url=?, title=?, company=?, opened_at=?, location=?, "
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


def import_notion_jobs(items: list[dict[str, Any]]) -> dict[str, Any]:
    """批次匯入 Notion 職缺；若 notion_url 相同（或無 url 時 company+title 相同）則更新，否則新增。"""
    conn = db.get_conn()
    created = 0
    updated = 0
    now = _now_iso()
    with db.LOCK:
        for item in items:
            fields = _normalize_fields(item)
            notion_url, title, company = fields[0], fields[1], fields[2]
            existing = None
            if notion_url:
                existing = conn.execute(
                    "SELECT id FROM notion_jobs WHERE notion_url=?",
                    (notion_url,),
                ).fetchone()
            if existing is None:
                existing = conn.execute(
                    "SELECT id FROM notion_jobs WHERE lower(company)=lower(?) AND lower(title)=lower(?)",
                    (company, title),
                ).fetchone()
            if existing is not None:
                conn.execute(
                    "UPDATE notion_jobs SET "
                    "updated_at=?, notion_url=?, title=?, company=?, opened_at=?, location=?, "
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
                    "created_at, updated_at, notion_url, title, company, opened_at, location, "
                    "remote_policy, salary, priority, application_status, jd_url, "
                    "skill_match, experience_match, target_career_path_json, career_capital_json, "
                    "transferable_experience, experience_gap, knowledge_gap, career_increment, "
                    "jd_text, company_summary"
                    ") VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (now, now, *fields),
                )
                created += 1
        conn.commit()
    return {"imported": created, "updated": updated, "total": created + updated}
