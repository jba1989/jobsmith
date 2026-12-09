from app.store import interviews


def test_interview_session_lifecycle_and_token_accounting():
    interviews.delete_all_sessions()

    sid = interviews.create_session(
        jd_text="Senior Backend Engineer\nPostgreSQL, Python, Docker",
        title="台灣大哥大｜全端軟體工程師",
        profile={"name": "謝忠霖", "summary": "資深工程師"},
        questions=[
            {"category": "技術", "question": "如何拆解核心系統架構與風險？"},
            {"category": "行為", "question": "分享一次跨角色協作經驗"},
        ],
        start_usage={"input_tokens": 1200, "output_tokens": 350, "cost_usd": 0.002, "latency_ms": 8000, "calls": 1},
        backend="agy_cli",
    )

    detail0 = interviews.get_session(sid)
    assert detail0 is not None
    assert detail0["status"] == "in_progress"
    assert detail0["question_count"] == 2
    assert detail0["answered_count"] == 0
    assert detail0["total_input_tokens"] == 1200
    assert detail0["total_output_tokens"] == 350
    assert detail0["total_tokens"] == 1550

    # 第 1 題第一次作答
    after_t0 = interviews.record_turn(
        sid,
        question_index=0,
        category="技術",
        question="如何拆解核心系統架構與風險？",
        answer="先做高低層次架構分析，再補測試護欄。",
        feedback={"score": 76, "strengths": ["脈絡清楚"], "improvements": ["補案例"], "sample_answer": "STAR..."},
        usage={"input_tokens": 2000, "output_tokens": 900, "cost_usd": 0.005, "latency_ms": 15000, "calls": 1, "backend": "agy_cli"},
    )
    assert after_t0 is not None
    assert after_t0["answered_count"] == 1
    assert after_t0["overall_score"] == 76
    assert after_t0["total_input_tokens"] == 3200
    assert after_t0["total_output_tokens"] == 1250

    # 第 1 題修改重答：應保留同一題並累加該題耗用的歷史 token（不遺失重練的花費）
    after_t0_retry = interviews.record_turn(
        sid,
        question_index=0,
        category="技術",
        question="如何拆解核心系統架構與風險？",
        answer="高低層次分析＋Binflux 75% 表單模組化＋Cypress E2E 護欄。",
        feedback={"score": 88, "strengths": ["結合真實戰績"], "improvements": [], "sample_answer": "升級版 STAR..."},
        usage={"input_tokens": 2100, "output_tokens": 950, "cost_usd": 0.0055, "latency_ms": 16000, "calls": 1, "backend": "agy_cli"},
    )
    assert after_t0_retry is not None
    assert after_t0_retry["answered_count"] == 1
    assert after_t0_retry["overall_score"] == 88
    assert after_t0_retry["turns"][0]["attempts"] == 2
    assert after_t0_retry["total_input_tokens"] == 1200 + 2000 + 2100
    assert after_t0_retry["total_output_tokens"] == 350 + 900 + 950

    # 完成總評
    done = interviews.save_summary(
        sid,
        summary={"overall_score": 85, "summary": "表現紮實", "advice": ["持續量化"]},
        usage={"input_tokens": 1500, "output_tokens": 400, "cost_usd": 0.003, "latency_ms": 9000, "calls": 1, "backend": "agy_cli"},
    )
    assert done is not None
    assert done["status"] == "completed"
    assert done["overall_score"] == 85
    assert done["total_input_tokens"] == 1200 + 2000 + 2100 + 1500
    assert done["total_output_tokens"] == 350 + 900 + 950 + 400

    listed = interviews.list_sessions()
    assert len(listed) == 1
    assert listed[0]["id"] == sid
    assert listed[0]["total_tokens"] == done["total_tokens"]

    assert interviews.delete_session(sid) is True
    assert interviews.get_session(sid) is None
