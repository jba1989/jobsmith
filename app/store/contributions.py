"""工作貢獻庫：依公司與價值評分 (5 → 1) 管理歷年開發 Issue 與 Senior 面試素材。"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from app.store import db


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clamp_value(raw: Any) -> int:
    try:
        v = int(round(float(raw)))
    except (TypeError, ValueError):
        v = 3
    return max(1, min(5, v))


def _str_list(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    return [str(x).strip() for x in raw if str(x).strip()]


def _normalize_story(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    summary = str(raw.get("summary") or "").strip()
    hooks = _str_list(raw.get("hooks"))
    qa = str(raw.get("qa") or "").strip()
    if not (summary or hooks or qa):
        return None
    return {"summary": summary, "hooks": hooks, "qa": qa}


def _row_to_dict(row: Any) -> dict[str, Any]:
    d = dict(row)
    try:
        d["categories"] = json.loads(d.pop("categories_json") or "[]")
    except (TypeError, ValueError):
        d["categories"] = []
    try:
        d["skills"] = json.loads(d.pop("skills_json") or "[]")
    except (TypeError, ValueError):
        d["skills"] = []
    try:
        story_raw = json.loads(d.pop("story_json") or "null")
        d["story"] = story_raw if isinstance(story_raw, dict) else None
    except (TypeError, ValueError):
        d["story"] = None
    d["senior_story"] = bool(d.get("senior_story"))
    d["value"] = _clamp_value(d.get("value"))
    return d


def _normalize_fields(payload: dict[str, Any]) -> tuple[Any, ...]:
    company = str(payload.get("company") or "").strip() or "未分類公司"
    role = str(payload.get("role") or "").strip()
    project = str(payload.get("project") or "").strip()
    value = _clamp_value(payload.get("value", 3))
    senior_story = 1 if payload.get("senior_story") else 0
    title = str(payload.get("title") or "").strip()
    if not title:
        raise ValueError("title is required")
    impact = str(payload.get("impact") or "").strip()
    categories = json.dumps(_str_list(payload.get("categories")), ensure_ascii=False)
    skills = json.dumps(_str_list(payload.get("skills")), ensure_ascii=False)
    issue_url = str(payload.get("issue_url") or "").strip()
    story_obj = _normalize_story(payload.get("story"))
    story = json.dumps(story_obj, ensure_ascii=False) if story_obj else None
    return (company, role, project, value, senior_story, title, impact, categories, skills, issue_url, story)


def list_contributions() -> list[dict[str, Any]]:
    conn = db.get_conn()
    with db.LOCK:
        rows = conn.execute(
            "SELECT id, created_at, updated_at, company, role, project, value, "
            "senior_story, title, impact, categories_json, skills_json, issue_url, story_json "
            "FROM contributions ORDER BY value DESC, id DESC"
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


def get_contribution(cid: int) -> dict[str, Any] | None:
    conn = db.get_conn()
    with db.LOCK:
        row = conn.execute(
            "SELECT id, created_at, updated_at, company, role, project, value, "
            "senior_story, title, impact, categories_json, skills_json, issue_url, story_json "
            "FROM contributions WHERE id=?",
            (cid,),
        ).fetchone()
    return _row_to_dict(row) if row else None


def create_contribution(payload: dict[str, Any]) -> dict[str, Any]:
    fields = _normalize_fields(payload)
    now = _now_iso()
    conn = db.get_conn()
    with db.LOCK:
        cur = conn.execute(
            "INSERT INTO contributions("
            "created_at, updated_at, company, role, project, value, senior_story, "
            "title, impact, categories_json, skills_json, issue_url, story_json"
            ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (now, now, *fields),
        )
        conn.commit()
        cid = int(cur.lastrowid)
    created = get_contribution(cid)
    assert created is not None
    return created


def update_contribution(cid: int, payload: dict[str, Any]) -> dict[str, Any] | None:
    fields = _normalize_fields(payload)
    now = _now_iso()
    conn = db.get_conn()
    with db.LOCK:
        cur = conn.execute(
            "UPDATE contributions SET updated_at=?, company=?, role=?, project=?, value=?, "
            "senior_story=?, title=?, impact=?, categories_json=?, skills_json=?, issue_url=?, story_json=? "
            "WHERE id=?",
            (now, *fields, cid),
        )
        conn.commit()
        if cur.rowcount == 0:
            return None
    return get_contribution(cid)


def delete_contribution(cid: int) -> bool:
    conn = db.get_conn()
    with db.LOCK:
        cur = conn.execute("DELETE FROM contributions WHERE id=?", (cid,))
        conn.commit()
        return cur.rowcount > 0


def import_contributions(items: list[dict[str, Any]]) -> dict[str, int]:
    """依 (company, title) upsert，避免重複匯入相同貢獻。"""
    inserted = 0
    updated = 0
    now = _now_iso()
    conn = db.get_conn()
    with db.LOCK:
        for item in items:
            fields = _normalize_fields(item)
            company, _, _, _, _, title, *_ = fields
            existing = conn.execute(
                "SELECT id FROM contributions WHERE company=? AND title=?",
                (company, title),
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE contributions SET updated_at=?, company=?, role=?, project=?, value=?, "
                    "senior_story=?, title=?, impact=?, categories_json=?, skills_json=?, issue_url=?, story_json=? "
                    "WHERE id=?",
                    (now, *fields, int(existing["id"])),
                )
                updated += 1
            else:
                conn.execute(
                    "INSERT INTO contributions("
                    "created_at, updated_at, company, role, project, value, senior_story, "
                    "title, impact, categories_json, skills_json, issue_url, story_json"
                    ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (now, now, *fields),
                )
                inserted += 1
        conn.commit()
    return {"inserted": inserted, "updated": updated}


def delete_all_contributions() -> None:
    conn = db.get_conn()
    with db.LOCK:
        conn.execute("DELETE FROM contributions")
        conn.commit()
