"""應用層 sqlite（與 LangGraph checkpoints 分開）：歷史投遞包 + 使用者記憶。

單一共用連線（check_same_thread=False 供 FastAPI threadpool 共用）；寫入用 LOCK 串行化。
路徑由 COPILOT_APP_DB 決定，預設 data/app.sqlite；測試用 :memory:（單例連線共用同一 in-memory DB）。
"""
from __future__ import annotations

import os
import sqlite3
import threading
from pathlib import Path

_ROOT = Path(__file__).parent.parent.parent
LOCK = threading.Lock()
_conn: sqlite3.Connection | None = None


def _db_path() -> str:
    return os.environ.get("COPILOT_APP_DB", str(_ROOT / "data" / "app.sqlite"))


def _init(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS packages("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, job_title TEXT, company TEXT, "
        "match_score INTEGER, jd_text TEXT, profile_json TEXT, package_json TEXT, approved INTEGER, "
        "thread_id TEXT)")
    # 既有資料庫缺欄位時補上：thread_id（冪等存檔用）、status（背景產生的生命週期）。
    cols = {r[1] for r in conn.execute("PRAGMA table_info(packages)").fetchall()}
    if "thread_id" not in cols:
        conn.execute("ALTER TABLE packages ADD COLUMN thread_id TEXT")
    if "status" not in cols:
        # 既有列視為已完成；新列先為 'running'，跑完有文件轉 'done'，無文件轉 'stopped'，失敗 'failed'。
        conn.execute("ALTER TABLE packages ADD COLUMN status TEXT DEFAULT 'done'")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS user_memory("
        "id INTEGER PRIMARY KEY CHECK (id=1), profile_json TEXT, preferences_json TEXT, updated_at TEXT)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS searches("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, label TEXT, "
        "ai_count INTEGER, company_count INTEGER, profile_json TEXT, payload_json TEXT)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS resume_checks("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, label TEXT, resume_label TEXT, "
        "candidate_name TEXT, overall_score INTEGER, assessment_mode TEXT, fallback_reason TEXT, "
        "profile_json TEXT, assessment_json TEXT)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS job_detail_cache("
        "url TEXT PRIMARY KEY, source TEXT, title TEXT, company TEXT, "
        "jd_text TEXT, company_info_json TEXT, structured_jd_json TEXT, fetched_at REAL)")
    job_cols = {r[1] for r in conn.execute("PRAGMA table_info(job_detail_cache)").fetchall()}
    if "structured_jd_json" not in job_cols:
        conn.execute("ALTER TABLE job_detail_cache ADD COLUMN structured_jd_json TEXT")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS company_cache("
        "cache_key TEXT PRIMARY KEY, company TEXT, info_json TEXT, fetched_at REAL)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS contributions("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, updated_at TEXT, "
        "company TEXT NOT NULL, role TEXT, project TEXT, value INTEGER NOT NULL DEFAULT 3, "
        "senior_story INTEGER NOT NULL DEFAULT 0, title TEXT NOT NULL, impact TEXT, "
        "categories_json TEXT, skills_json TEXT, issue_url TEXT, story_json TEXT)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS inbox_jobs("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, updated_at TEXT, "
        "source TEXT DEFAULT 'notion', source_url TEXT, source_note TEXT, "
        "title TEXT NOT NULL, company TEXT NOT NULL, "
        "opened_at TEXT, location TEXT, remote_policy TEXT, salary TEXT, "
        "priority TEXT, application_status TEXT, jd_url TEXT, "
        "skill_match REAL, experience_match REAL, "
        "target_career_path_json TEXT, career_capital_json TEXT, "
        "transferable_experience TEXT, experience_gap TEXT, knowledge_gap TEXT, "
        "career_increment TEXT, jd_text TEXT, company_summary TEXT)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS interview_sessions("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, updated_at TEXT, "
        "title TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'in_progress', "
        "backend TEXT DEFAULT '', candidate_name TEXT DEFAULT '', "
        "question_count INTEGER NOT NULL DEFAULT 0, answered_count INTEGER NOT NULL DEFAULT 0, "
        "overall_score INTEGER, total_input_tokens INTEGER NOT NULL DEFAULT 0, "
        "total_output_tokens INTEGER NOT NULL DEFAULT 0, total_cost_usd REAL NOT NULL DEFAULT 0.0, "
        "total_uncached_input_tokens INTEGER NOT NULL DEFAULT 0, "
        "total_cache_read_tokens INTEGER NOT NULL DEFAULT 0, "
        "jd_text TEXT, compact_jd_text TEXT, jd_clean_meta_json TEXT, "
        "profile_json TEXT, questions_json TEXT, turns_json TEXT, "
        "summary_json TEXT, start_usage_json TEXT, summary_usage_json TEXT)")
    iv_cols = {r[1] for r in conn.execute("PRAGMA table_info(interview_sessions)").fetchall()}
    for col_name, col_def in (
        ("total_uncached_input_tokens", "INTEGER NOT NULL DEFAULT 0"),
        ("total_cache_read_tokens", "INTEGER NOT NULL DEFAULT 0"),
        ("compact_jd_text", "TEXT"),
        ("jd_clean_meta_json", "TEXT"),
    ):
        if col_name not in iv_cols:
            conn.execute(f"ALTER TABLE interview_sessions ADD COLUMN {col_name} {col_def}")
    conn.commit()


def get_conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        db_path = _db_path()
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30.0)
        _conn.row_factory = sqlite3.Row
        if db_path != ":memory:":
            _conn.execute("PRAGMA journal_mode=WAL")
            _conn.execute("PRAGMA busy_timeout=5000")
        _init(_conn)
    return _conn


def init_db() -> None:
    get_conn()
