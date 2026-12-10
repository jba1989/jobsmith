from app.store import interviews


def test_interview_session_lifecycle_and_token_accounting():
    interviews.delete_all_sessions()

    sid = interviews.create_session(
        jd_text="Senior Backend Engineer\nPostgreSQL, Python, Docker\n員工福利：三節禮券",
        compact_jd_text="Senior Backend Engineer\nPostgreSQL, Python, Docker",
        jd_clean_meta={
            "original_chars": 60,
            "cleaned_chars": 48,
            "saved_pct": 20,
            "mode": "llm_cheap",
            "clean_usage": {"input_tokens": 500, "output_tokens": 100, "uncached_input_tokens": 200, "cache_read_tokens": 300},
        },
        title="台灣大哥大｜全端軟體工程師",
        profile={"name": "謝忠霖", "summary": "資深工程師"},
        questions=[
            {"category": "技術", "question": "如何拆解核心系統架構與風險？"},
            {"category": "行為", "question": "分享一次跨角色協作經驗"},
        ],
        start_usage={"input_tokens": 1200, "output_tokens": 350, "uncached_input_tokens": 400, "cache_read_tokens": 800, "cost_usd": 0.002, "latency_ms": 8000, "calls": 1},
        backend="agy_cli",
    )

    detail0 = interviews.get_session(sid)
    assert detail0 is not None
    assert detail0["status"] == "in_progress"
    assert detail0["question_count"] == 2
    assert detail0["answered_count"] == 0
    assert detail0["compact_jd_text"] == "Senior Backend Engineer\nPostgreSQL, Python, Docker"
    assert detail0["total_input_tokens"] == 1700
    assert detail0["total_uncached_input_tokens"] == 600
    assert detail0["total_cache_read_tokens"] == 1100
    assert detail0["total_output_tokens"] == 450
    assert detail0["total_tokens"] == 2150

    # 第 1 題第一次作答（含 prompt_snapshot）
    snap = {
        "system_chars": 2000,
        "jd_original_chars": 60,
        "jd_sent_chars": 48,
        "question_answer_chars": 40,
        "context_chars": 1500,
        "profile_raw_chars": 3900,
        "schema_chars": 900,
        "total_prompt_chars": 4488,
        "system_prompt": "SYS",
        "human_prompt": "HUMAN",
    }
    after_t0 = interviews.record_turn(
        sid,
        question_index=0,
        category="技術",
        question="如何拆解核心系統架構與風險？",
        answer="先做高低層次架構分析，再補測試護欄。",
        feedback={"score": 76, "strengths": ["脈絡清楚"], "improvements": ["補案例"], "sample_answer": "STAR..."},
        usage={"input_tokens": 22000, "output_tokens": 900, "uncached_input_tokens": 2000, "cache_read_tokens": 20000, "cost_usd": 0.005, "latency_ms": 15000, "calls": 1, "backend": "agy_cli"},
        prompt_snapshot=snap,
    )
    assert after_t0 is not None
    assert after_t0["answered_count"] == 1
    assert after_t0["overall_score"] == 76
    assert after_t0["turns"][0]["prompt_snapshot"]["jd_sent_chars"] == 48
    assert after_t0["total_input_tokens"] == 1700 + 22000
    assert after_t0["total_uncached_input_tokens"] == 600 + 2000
    assert after_t0["total_cache_read_tokens"] == 1100 + 20000
    assert after_t0["total_output_tokens"] == 450 + 900

    # 第 1 題修改重答：應保留同一題並累加該題耗用的歷史 token（不遺失重練的花費）
    after_t0_retry = interviews.record_turn(
        sid,
        question_index=0,
        category="技術",
        question="如何拆解核心系統架構與風險？",
        answer="高低層次分析＋Binflux 75% 表單模組化＋Cypress E2E 護欄。",
        feedback={"score": 88, "strengths": ["結合真實戰績"], "improvements": [], "sample_answer": "升級版 STAR..."},
        usage={"input_tokens": 22100, "output_tokens": 950, "uncached_input_tokens": 2100, "cache_read_tokens": 20000, "cost_usd": 0.0055, "latency_ms": 16000, "calls": 1, "backend": "agy_cli"},
        prompt_snapshot=snap,
    )
    assert after_t0_retry is not None
    assert after_t0_retry["answered_count"] == 1
    assert after_t0_retry["overall_score"] == 88
    assert after_t0_retry["turns"][0]["attempts"] == 2
    assert after_t0_retry["total_input_tokens"] == 1700 + 22000 + 22100
    assert after_t0_retry["total_uncached_input_tokens"] == 600 + 2000 + 2100
    assert after_t0_retry["total_output_tokens"] == 450 + 900 + 950

    # 完成總評
    done = interviews.save_summary(
        sid,
        summary={"overall_score": 85, "summary": "表現紮實", "advice": ["持續量化"]},
        usage={"input_tokens": 21500, "output_tokens": 400, "uncached_input_tokens": 1500, "cache_read_tokens": 20000, "cost_usd": 0.003, "latency_ms": 9000, "calls": 1, "backend": "agy_cli"},
    )
    assert done is not None
    assert done["status"] == "completed"
    assert done["overall_score"] == 85
    assert done["total_input_tokens"] == 1700 + 22000 + 22100 + 21500
    assert done["total_uncached_input_tokens"] == 600 + 2000 + 2100 + 1500
    assert done["total_output_tokens"] == 450 + 900 + 950 + 400

    listed = interviews.list_sessions()
    assert len(listed) == 1
    assert listed[0]["id"] == sid
    assert listed[0]["total_tokens"] == done["total_tokens"]

    assert interviews.delete_session(sid) is True
    assert interviews.get_session(sid) is None


def test_update_session_compact_jd_backfills_legacy_session():
    interviews.delete_all_sessions()

    sid = interviews.create_session(
        jd_text="Legacy JD with perks",
        title="Legacy Session",
        questions=[{"category": "技術", "question": "Q1"}],
        start_usage={"input_tokens": 1000, "output_tokens": 200, "uncached_input_tokens": 300, "cache_read_tokens": 700},
        backend="agy_cli",
    )
    before = interviews.get_session(sid)
    assert before is not None
    assert before["compact_jd_text"] == ""
    assert before["total_input_tokens"] == 1000

    updated = interviews.update_session_compact_jd(
        sid,
        compact_jd_text="Core JD only",
        jd_clean_meta={
            "original_chars": 20,
            "cleaned_chars": 12,
            "saved_pct": 40,
            "mode": "llm_cheap",
            "clean_usage": {
                "input_tokens": 400,
                "output_tokens": 80,
                "uncached_input_tokens": 400,
                "cache_read_tokens": 0,
                "harness_mode": "pure_llm",
            },
        },
    )
    assert updated is not None
    assert updated["compact_jd_text"] == "Core JD only"
    assert updated["jd_clean_meta"]["mode"] == "llm_cheap"
    assert updated["jd_clean_meta"]["clean_usage"]["harness_mode"] == "pure_llm"
    assert updated["total_input_tokens"] == 1400
    assert updated["total_uncached_input_tokens"] == 700
    assert updated["total_output_tokens"] == 280
