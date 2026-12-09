"""面試模擬練習紀錄：逐題即時自動存檔（題目、回答、教練回饋、總評）與每次問答 input/output token 統計。"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from app.store import db


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _derive_title(title: str, jd_text: str) -> str:
    clean = (title or "").strip()
    if clean:
        return clean[:120]
    for line in (jd_text or "").splitlines():
        s = line.strip()
        if s:
            return s[:80]
    return "面試練習"


def _load_json(raw: Any, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return default


def _normalize_usage(usage: dict[str, Any] | None) -> dict[str, Any]:
    u = usage or {}
    in_tok = max(0, int(u.get("input_tokens") or 0))
    out_tok = max(0, int(u.get("output_tokens") or 0))
    return {
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": in_tok + out_tok,
        "cost_usd": round(float(u.get("cost_usd") or 0.0), 6),
        "latency_ms": max(0, int(u.get("latency_ms") or 0)),
        "calls": max(0, int(u.get("calls") or 0)),
        "backend": str(u.get("backend") or ""),
    }


def _recompute_totals(
    start_usage: dict[str, Any] | None,
    turns: list[dict[str, Any]],
    summary_usage: dict[str, Any] | None,
) -> tuple[int, int, float]:
    buckets: list[dict[str, Any]] = []
    if isinstance(start_usage, dict):
        buckets.append(start_usage)
    for turn in turns:
        if isinstance(turn, dict):
            # 若同一題重答過，加上歷史嘗試或最新 usage；若有 cumulative_usage 優先用累計，否則用單次 usage
            u = turn.get("cumulative_usage") or turn.get("usage")
            if isinstance(u, dict):
                buckets.append(u)
    if isinstance(summary_usage, dict):
        buckets.append(summary_usage)
    in_total = sum(int(b.get("input_tokens") or 0) for b in buckets)
    out_total = sum(int(b.get("output_tokens") or 0) for b in buckets)
    cost_total = round(sum(float(b.get("cost_usd") or 0.0) for b in buckets), 6)
    return in_total, out_total, cost_total


def _avg_turn_score(turns: list[dict[str, Any]]) -> int | None:
    scores = [int(t.get("score") or 0) for t in turns if isinstance(t, dict) and t.get("answer")]
    if not scores:
        return None
    return round(sum(scores) / len(scores))


def create_session(
    *,
    jd_text: str,
    title: str = "",
    profile: dict[str, Any] | None = None,
    questions: list[dict[str, Any]] | None = None,
    start_usage: dict[str, Any] | None = None,
    backend: str = "",
) -> int:
    now = _now_iso()
    qs = list(questions or [])
    norm_start = _normalize_usage(start_usage)
    if backend and not norm_start["backend"]:
        norm_start["backend"] = backend
    in_tok, out_tok, cost = _recompute_totals(norm_start, [], None)
    candidate_name = str((profile or {}).get("name") or "").strip()[:120]
    # 儲存精簡 profile（排除過長 raw_text 重複佔空間，保留足夠繼續練習的欄位與 highlights）
    stored_profile = None
    if isinstance(profile, dict):
        stored_profile = dict(profile)

    conn = db.get_conn()
    with db.LOCK:
        cur = conn.execute(
            "INSERT INTO interview_sessions("
            "created_at, updated_at, title, status, backend, candidate_name, "
            "question_count, answered_count, overall_score, "
            "total_input_tokens, total_output_tokens, total_cost_usd, "
            "jd_text, profile_json, questions_json, turns_json, "
            "summary_json, start_usage_json, summary_usage_json"
            ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                now,
                now,
                _derive_title(title, jd_text),
                "in_progress",
                (backend or norm_start["backend"])[:60],
                candidate_name,
                len(qs),
                0,
                None,
                in_tok,
                out_tok,
                cost,
                jd_text or "",
                json.dumps(stored_profile, ensure_ascii=False) if stored_profile else None,
                json.dumps(qs, ensure_ascii=False),
                "[]",
                None,
                json.dumps(norm_start, ensure_ascii=False),
                None,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)


def record_turn(
    session_id: int,
    *,
    question_index: int | None = None,
    category: str = "",
    question: str,
    answer: str,
    feedback: dict[str, Any],
    usage: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """寫入或更新單題作答紀錄與該次問答消耗的 token，並即時重算整場累計 token。"""
    now = _now_iso()
    norm_usage = _normalize_usage(usage)
    score = int(feedback.get("score") or 0)
    conn = db.get_conn()
    with db.LOCK:
        row = conn.execute(
            "SELECT * FROM interview_sessions WHERE id=?",
            (session_id,),
        ).fetchone()
        if not row:
            return None
        turns: list[dict[str, Any]] = _load_json(row["turns_json"], [])
        if not isinstance(turns, list):
            turns = []
        start_usage = _load_json(row["start_usage_json"], None)
        summary_usage = _load_json(row["summary_usage_json"], None)
        summary_obj = _load_json(row["summary_json"], None)

        q_idx = question_index if question_index is not None else len(turns)
        existing_pos = next(
            (i for i, t in enumerate(turns) if isinstance(t, dict) and t.get("question_index") == q_idx),
            None,
        )
        prev_cum = {}
        attempts = 1
        if existing_pos is not None:
            prev_turn = turns[existing_pos]
            prev_cum = prev_turn.get("cumulative_usage") or prev_turn.get("usage") or {}
            attempts = int(prev_turn.get("attempts") or 1) + 1

        cum_in = int(prev_cum.get("input_tokens") or 0) + norm_usage["input_tokens"]
        cum_out = int(prev_cum.get("output_tokens") or 0) + norm_usage["output_tokens"]
        cum_usage = {
            "input_tokens": cum_in,
            "output_tokens": cum_out,
            "total_tokens": cum_in + cum_out,
            "cost_usd": round(float(prev_cum.get("cost_usd") or 0.0) + norm_usage["cost_usd"], 6),
            "latency_ms": int(prev_cum.get("latency_ms") or 0) + norm_usage["latency_ms"],
            "calls": int(prev_cum.get("calls") or 0) + norm_usage["calls"],
            "backend": norm_usage["backend"] or str(prev_cum.get("backend") or ""),
        }

        entry = {
            "question_index": q_idx,
            "category": category,
            "question": question,
            "answer": answer,
            "score": score,
            "feedback": feedback,
            "usage": norm_usage,
            "cumulative_usage": cum_usage,
            "attempts": attempts,
            "answered_at": now,
        }
        if existing_pos is not None:
            turns[existing_pos] = entry
        else:
            turns.append(entry)
        turns.sort(key=lambda t: int(t.get("question_index", 0)))

        in_total, out_total, cost_total = _recompute_totals(start_usage, turns, summary_usage)
        overall_score = (
            int(summary_obj.get("overall_score"))
            if isinstance(summary_obj, dict) and summary_obj.get("overall_score") is not None
            else _avg_turn_score(turns)
        )
        backend = norm_usage["backend"] or str(row["backend"] or "")
        conn.execute(
            "UPDATE interview_sessions SET updated_at=?, backend=?, answered_count=?, "
            "overall_score=?, total_input_tokens=?, total_output_tokens=?, total_cost_usd=?, "
            "turns_json=? WHERE id=?",
            (
                now,
                backend[:60],
                len(turns),
                overall_score,
                in_total,
                out_total,
                cost_total,
                json.dumps(turns, ensure_ascii=False),
                session_id,
            ),
        )
        conn.commit()
    return get_session(session_id)


def save_summary(
    session_id: int,
    *,
    summary: dict[str, Any],
    usage: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    now = _now_iso()
    norm_usage = _normalize_usage(usage)
    conn = db.get_conn()
    with db.LOCK:
        row = conn.execute(
            "SELECT * FROM interview_sessions WHERE id=?",
            (session_id,),
        ).fetchone()
        if not row:
            return None
        turns = _load_json(row["turns_json"], [])
        start_usage = _load_json(row["start_usage_json"], None)
        in_total, out_total, cost_total = _recompute_totals(start_usage, turns, norm_usage)
        overall = int(summary.get("overall_score") or 0)
        backend = norm_usage["backend"] or str(row["backend"] or "")
        conn.execute(
            "UPDATE interview_sessions SET updated_at=?, status='completed', backend=?, "
            "overall_score=?, total_input_tokens=?, total_output_tokens=?, total_cost_usd=?, "
            "summary_json=?, summary_usage_json=? WHERE id=?",
            (
                now,
                backend[:60],
                overall,
                in_total,
                out_total,
                cost_total,
                json.dumps(summary, ensure_ascii=False),
                json.dumps(norm_usage, ensure_ascii=False),
                session_id,
            ),
        )
        conn.commit()
    return get_session(session_id)


def list_sessions() -> list[dict[str, Any]]:
    conn = db.get_conn()
    with db.LOCK:
        rows = conn.execute(
            "SELECT id, created_at, updated_at, title, status, backend, candidate_name, "
            "question_count, answered_count, overall_score, "
            "total_input_tokens, total_output_tokens, total_cost_usd "
            "FROM interview_sessions ORDER BY updated_at DESC, id DESC"
        ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        d["total_tokens"] = int(d.get("total_input_tokens") or 0) + int(d.get("total_output_tokens") or 0)
        out.append(d)
    return out


def get_session(session_id: int) -> dict[str, Any] | None:
    conn = db.get_conn()
    with db.LOCK:
        row = conn.execute(
            "SELECT * FROM interview_sessions WHERE id=?",
            (session_id,),
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    d["profile"] = _load_json(d.pop("profile_json", None), None)
    d["questions"] = _load_json(d.pop("questions_json", None), [])
    d["turns"] = _load_json(d.pop("turns_json", None), [])
    d["summary"] = _load_json(d.pop("summary_json", None), None)
    d["start_usage"] = _load_json(d.pop("start_usage_json", None), None)
    d["summary_usage"] = _load_json(d.pop("summary_usage_json", None), None)
    d["total_tokens"] = int(d.get("total_input_tokens") or 0) + int(d.get("total_output_tokens") or 0)
    return d


def delete_session(session_id: int) -> bool:
    conn = db.get_conn()
    with db.LOCK:
        cur = conn.execute("DELETE FROM interview_sessions WHERE id=?", (session_id,))
        conn.commit()
        return cur.rowcount > 0


def delete_all_sessions() -> None:
    conn = db.get_conn()
    with db.LOCK:
        conn.execute("DELETE FROM interview_sessions")
        conn.commit()
