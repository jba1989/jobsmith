"""職缺詳情與公司介紹的 SQLite 快取（具 TTL，減少對外部來源網站重複請求）。"""
from __future__ import annotations

import json
import time

from app.store import db

DEFAULT_TTL_SECONDS = 24 * 60 * 60  # 24 小時
COMPANY_RESEARCH_TTL_SECONDS = 30 * 24 * 60 * 60  # 公司情報保存 30 天，超過再更新


def normalize_company_key(company: str, kind: str = "source") -> str:
    """正規化公司快取鍵（避免全形/空白/大小寫差異重複抓取）。"""
    cleaned = " ".join((company or "").strip().lower().split())
    return f"{kind}:{cleaned}"


def get_cached_job(url: str, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> dict | None:
    """依職缺 URL 讀取未過期的快取；過期或不存在回 None。"""
    key = (url or "").strip()
    if not key:
        return None
    conn = db.get_conn()
    with db.LOCK:
        row = conn.execute(
            "SELECT url, source, title, company, jd_text, company_info_json, structured_jd_json, fetched_at "
            "FROM job_detail_cache WHERE url=?",
            (key,),
        ).fetchone()
    if not row:
        return None
    if time.time() - float(row["fetched_at"] or 0) > ttl_seconds:
        return None
    company_info = None
    if row["company_info_json"]:
        try:
            company_info = json.loads(row["company_info_json"])
        except (TypeError, ValueError):
            company_info = None
    structured_jd = None
    if row["structured_jd_json"]:
        try:
            structured_jd = json.loads(row["structured_jd_json"])
        except (TypeError, ValueError):
            structured_jd = None
    return {
        "url": row["url"],
        "source": row["source"] or "",
        "title": row["title"] or "",
        "company": row["company"] or "",
        "text": row["jd_text"] or "",
        "company_info": company_info,
        "structured_jd": structured_jd,
        "fetched_at": float(row["fetched_at"] or 0),
    }


def save_cached_job(
    url: str,
    *,
    source: str,
    title: str,
    company: str,
    jd_text: str,
    company_info: dict | None = None,
    structured_jd: dict | None = None,
) -> None:
    """寫入或更新單筆職缺詳情快取。"""
    key = (url or "").strip()
    if not key:
        return
    conn = db.get_conn()
    now = time.time()
    info_json = json.dumps(company_info, ensure_ascii=False) if company_info else None
    structured_json = json.dumps(structured_jd, ensure_ascii=False) if structured_jd else None
    with db.LOCK:
        conn.execute(
            "INSERT INTO job_detail_cache("
            "url, source, title, company, jd_text, company_info_json, structured_jd_json, fetched_at"
            ") VALUES(?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(url) DO UPDATE SET "
            "source=excluded.source, title=excluded.title, company=excluded.company, "
            "jd_text=excluded.jd_text, "
            "company_info_json=COALESCE(excluded.company_info_json, job_detail_cache.company_info_json), "
            "structured_jd_json=COALESCE(excluded.structured_jd_json, job_detail_cache.structured_jd_json), "
            "fetched_at=excluded.fetched_at",
            (key, source, title, company, jd_text, info_json, structured_json, now),
        )
        conn.commit()


def get_cached_company(key: str, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> dict | None:
    """依公司快取鍵讀取未過期的公司資訊。"""
    if not key or key.endswith(":"):
        return None
    conn = db.get_conn()
    with db.LOCK:
        row = conn.execute(
            "SELECT info_json, fetched_at FROM company_cache WHERE cache_key=?",
            (key,),
        ).fetchone()
    if not row:
        return None
    if time.time() - float(row["fetched_at"] or 0) > ttl_seconds:
        return None
    try:
        return json.loads(row["info_json"] or "{}")
    except (TypeError, ValueError):
        return None


def save_cached_company(key: str, company: str, info: dict) -> None:
    """寫入或更新公司資訊快取。"""
    if not key or key.endswith(":") or not info:
        return
    conn = db.get_conn()
    now = time.time()
    info_json = json.dumps(info, ensure_ascii=False)
    with db.LOCK:
        conn.execute(
            "INSERT INTO company_cache(cache_key, company, info_json, fetched_at) "
            "VALUES(?, ?, ?, ?) "
            "ON CONFLICT(cache_key) DO UPDATE SET "
            "company=excluded.company, info_json=excluded.info_json, fetched_at=excluded.fetched_at",
            (key, company, info_json, now),
        )
        conn.commit()


def get_cached_companies_map(
    companies: list[str],
    *,
    kind: str = "research",
    ttl_seconds: int = COMPANY_RESEARCH_TTL_SECONDS,
) -> dict[str, dict]:
    """批次讀取多間公司未過期的快取資訊，回傳 {normalized_key: info_dict}。"""
    keys = list({normalize_company_key(c, kind) for c in companies if (c or "").strip()})
    if not keys:
        return {}
    placeholders = ",".join("?" for _ in keys)
    conn = db.get_conn()
    with db.LOCK:
        rows = conn.execute(
            f"SELECT cache_key, info_json, fetched_at FROM company_cache WHERE cache_key IN ({placeholders})",
            keys,
        ).fetchall()
    now = time.time()
    result: dict[str, dict] = {}
    for row in rows:
        if now - float(row["fetched_at"] or 0) > ttl_seconds:
            continue
        try:
            data = json.loads(row["info_json"] or "{}")
            if isinstance(data, dict) and data:
                result[row["cache_key"]] = data
        except (TypeError, ValueError):
            continue
    return result
