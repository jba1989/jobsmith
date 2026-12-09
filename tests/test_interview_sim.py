from app.agents import interview_sim as iv
from app.llm_errors import LLMResponseFormatError
from app.models import (
    AnswerFeedback,
    InterviewQuestion,
    InterviewQuestionList,
    InterviewSummary,
    Profile,
)
from tests.conftest import FakeLLM


class BrokenLLM:
    def with_structured_output(self, schema):
        return self

    def invoke(self, messages):
        raise LLMResponseFormatError("bad json", kind="json")


def _p():
    return Profile(name="王", summary="後端工程師", skills=["Python", "FastAPI"], raw_text="…")


def test_generate_questions(monkeypatch):
    canned = InterviewQuestionList(items=[
        InterviewQuestion(category="技術", question="介紹一個你做過的系統"),
    ])
    monkeypatch.setattr(iv, "get_llm", lambda tier: FakeLLM(canned))
    qs = iv.generate_questions("AI 工程師 JD", _p(), n=1)
    assert len(qs) == 1 and qs[0].question == "介紹一個你做過的系統"


def test_generate_questions_caps_at_n(monkeypatch):
    canned = InterviewQuestionList(items=[InterviewQuestion(question=f"q{i}") for i in range(10)])
    monkeypatch.setattr(iv, "get_llm", lambda tier: FakeLLM(canned))
    assert len(iv.generate_questions("JD", _p(), n=6)) == 6


def test_evaluate_answer(monkeypatch):
    fb = AnswerFeedback(score=80, strengths=["具體"], improvements=["量化"], sample_answer="…")
    monkeypatch.setattr(iv, "get_llm", lambda tier: FakeLLM(fb))
    out = iv.evaluate_answer("題", "答", "JD", _p())
    assert out.score == 80 and out.improvements == ["量化"]


def test_summarize(monkeypatch):
    s = InterviewSummary(overall_score=78, summary="整體不錯", advice=["多準備系統設計"])
    monkeypatch.setattr(iv, "get_llm", lambda tier: FakeLLM(s))
    out = iv.summarize("JD", [{"question": "q", "answer": "a"}])
    assert out.overall_score == 78 and out.advice


def test_generate_questions_falls_back_when_llm_format_fails(monkeypatch):
    monkeypatch.setattr(iv, "get_llm", lambda tier: BrokenLLM())

    qs = iv.generate_questions("AI 工程師 JD，需要 Python 與 RAG", _p(), n=4)

    assert len(qs) == 4
    assert qs[0].category == "技術"
    assert any("Python" in q.question or "FastAPI" in q.question for q in qs)


def test_evaluate_answer_falls_back_when_llm_format_fails(monkeypatch):
    monkeypatch.setattr(iv, "get_llm", lambda tier: BrokenLLM())

    out = iv.evaluate_answer("請介紹專案", "我用 Python 建置 API，讓延遲降低 30%。", "JD", _p())

    assert 0 <= out.score <= 100
    assert out.strengths
    assert out.improvements
    assert out.sample_answer


def test_summarize_falls_back_when_llm_format_fails(monkeypatch):
    monkeypatch.setattr(iv, "get_llm", lambda tier: BrokenLLM())

    out = iv.summarize("JD", [{"question": "q", "answer": "我用 Python 建置 API。"}])

    assert 0 <= out.overall_score <= 100
    assert out.summary
    assert out.advice


def test_evaluate_answer_falls_back_when_llm_returns_unusable_zero(monkeypatch):
    fb = AnswerFeedback(score=0, strengths=[], improvements=[], sample_answer="")
    monkeypatch.setattr(iv, "get_llm", lambda tier: FakeLLM(fb))

    out = iv.evaluate_answer(
        "請說明你如何導入 AI agent。",
        "我導入 Codex 與 Claude Code，把規格、測試與實作流程串起來，交付時間下降 30%。",
        "AI Engineer",
        _p(),
    )

    assert out.score > 0
    assert out.strengths
    assert out.improvements


def test_evaluate_answer_falls_back_when_llm_scores_substantive_answer_zero(monkeypatch):
    fb = AnswerFeedback(
        score=0,
        strengths=["有提到工具"],
        improvements=["可以更完整"],
        sample_answer="範例回答",
    )
    monkeypatch.setattr(iv, "get_llm", lambda tier: FakeLLM(fb))

    out = iv.evaluate_answer(
        "請說明你如何導入 AI agent。",
        "我導入 Codex 與 Claude Code，把規格、測試與實作流程串起來，交付時間下降 30%。",
        "AI Engineer",
        _p(),
    )

    assert out.score > 0
    assert out.score != fb.score


def test_summarize_falls_back_when_llm_returns_unusable_zero(monkeypatch):
    summary = InterviewSummary(overall_score=0, summary="", advice=[])
    monkeypatch.setattr(iv, "get_llm", lambda tier: FakeLLM(summary))

    out = iv.summarize(
        "AI Engineer",
        [{"question": "Q", "answer": "我用 AI agent workflow 改善交付速度 30%。"}],
    )

    assert out.overall_score > 0
    assert out.summary
    assert out.advice


def test_evaluate_answer_prompt_excludes_raw_text_and_injects_high_value_highlights(monkeypatch):
    captured = {}
    fb = AnswerFeedback(
        score=86,
        strengths=["觀點清楚"],
        improvements=["接上 Synology BOM 案例"],
        matched_experiences=["Synology｜BOM 查詢兩階段重寫"],
        quantification_guide="比較 p90 延遲與掃描列數，並以 EXPLAIN ANALYZE 建立基準。",
        sample_answer="【S 情境】…【T 任務與挑戰】…【A 我的判斷與關鍵行動】…【R 量化成果與對貴公司的價值】…",
    )

    class CapLLM:
        def with_structured_output(self, schema):
            return self

        def invoke(self, messages):
            captured["system"] = messages[0][1]
            captured["human"] = messages[1][1]
            return fb

    monkeypatch.setattr(iv, "get_llm", lambda tier: CapLLM())
    profile = Profile(
        name="謝忠霖",
        summary="資深後端工程師",
        skills=["PostgreSQL", "Laravel", "Python"],
        experiences=[
            "Synology Inc.｜Software Engineer（2021.11 – 至今）：排查 268 萬筆 BOM PostgreSQL 查詢瓶頸由 3.08 秒降至毫秒級；優化 CI 測試由 1,120.8 秒降至 161.5 秒（86%）。",
        ],
        raw_text="RAW_RESUME_NOISE_SHOULD_NOT_BE_DUMPED_INTO_INTERVIEW_PROMPT",
    )

    out = iv.evaluate_answer(
        "遇到資料庫查詢效能瓶頸時你怎麼排查與驗證？",
        "我會先看查詢計畫找出慢的地方，調整索引或查詢結構後確認結果正確。",
        "Senior Backend Engineer (PostgreSQL)",
        profile,
    )

    assert "RAW_RESUME_NOISE_SHOULD_NOT_BE_DUMPED_INTO_INTERVIEW_PROMPT" not in captured["human"]
    assert "BOM" in captured["human"]
    assert "只根據回答內容評估" not in captured["system"]
    assert "quantification_guide" in captured["system"]
    assert out.matched_experiences == ["Synology｜BOM 查詢兩階段重寫"]
    assert "EXPLAIN ANALYZE" in out.quantification_guide


def test_fallback_feedback_grounds_star_and_quantification_in_matched_experience(monkeypatch):
    monkeypatch.setattr(iv, "get_llm", lambda tier: BrokenLLM())
    profile = Profile(
        name="謝忠霖",
        summary="資深後端工程師",
        skills=["PostgreSQL", "Laravel"],
        experiences=[
            "Synology Inc.｜Software Engineer（2021.11 – 至今）：重構庫存 API，SQL 查詢由 210 次降至 14 次，回應時間由 3.08 秒縮至 427 毫秒。",
        ],
        raw_text="",
    )

    out = iv.evaluate_answer(
        "請分享一次 API 效能優化經驗",
        "我當時針對重複的庫存邏輯做重構並減少不必要的 SQL 查詢。",
        "後端工程師",
        profile,
    )

    assert out.matched_experiences
    assert "210" in out.sample_answer or "427" in out.sample_answer
    assert "【S 情境】" in out.sample_answer
    assert "【R 量化成果" in out.sample_answer
    assert "量化評估" in out.quantification_guide
    assert out.feedback_mode == "fallback"
    assert out.fallback_reason


def test_fallback_feedback_handles_strategy_takeover_question_without_derailing_to_bug_story(monkeypatch):
    monkeypatch.setattr(iv, "get_llm", lambda tier: BrokenLLM())
    profile = Profile(
        name="謝忠霖",
        summary="資深軟體工程師",
        skills=["PostgreSQL", "Laravel", "Python"],
        experiences=[
            "Synology Inc.｜Software Engineer（2021.11 – 至今）：重構兩支重複約 80% 商業邏輯的庫存 API（210→14 次查詢）；優化 CI 測試環境由 1,120.8 秒降至 161.5 秒（約 86%）。",
        ],
    )

    out = iv.evaluate_answer(
        "如果要接手這份 JD 的核心系統，你會如何拆解架構與風險？",
        "我做過 AI 分析，依照高層次與低層次來分析目前的系統架構。在了解通盤設計後規劃新功能避免衝突，並透過撰寫測試代碼確保品質穩定。",
        "全端軟體工程師",
        profile,
    )

    assert out.feedback_mode == "fallback"
    assert "策略與架構拆解題" in " ".join(out.improvements)
    assert "架構收斂" in out.quantification_guide
    assert "如果接手這份職缺的核心系統" in out.sample_answer
    assert "。。" not in out.sample_answer
    assert "。；" not in out.sample_answer
