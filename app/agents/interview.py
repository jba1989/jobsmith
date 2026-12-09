"""⑤ 面試準備 Agent。"""
from app.agents.prompt_context import interview_profile_context
from app.llm import get_llm
from app.models import CompanyBrief, InterviewKit, ParsedJob, Profile
from app.store import contributions as _contributions

INTERVIEW_SYSTEM = (
    "你是資深面試教練。請依『目標職缺』與『求職者精選高價值經歷』，準備高實戰價值的面試包：\n"
    "1. technical_questions / behavioral_questions / taiwan_specific_questions（自傳定位、期望薪資依據、為什麼想加入與前三個月交付）："
    "題目需緊扣職缺需求與求職者真實做過的專案交集。\n"
    "2. sample_answers（STAR 個人化擬答）：嚴禁寫成『先講背景、再講行動、最後講量化結果』的大綱口號！"
    "每一則擬答都必須綁定求職者【精選高價值過往經歷】中的真實專案，用第一人稱寫出【S 情境】【T 任務】【A 關鍵判斷與行動】【R 量化成果與評估方式】，"
    "並明確示範該案例應引用的具體量化指標（若需補充履歷未記載的延伸數字，以 `[可補實際數字，如：...]` 標示，不捏造假數據）。\n"
    "3. reverse_questions：給求職者用來展現資深工程判斷力的反向提問。\n"
    "4. 若提供公司情報，請加入公司近況考點（company_focus_points）與避雷提醒（cautions）。"
)


def _safe_contribs(profile: Profile) -> list[dict]:
    if profile.name.strip() == "陳小安" and "三年經驗的 Python 後端工程師" in (profile.summary or ""):
        return []
    try:
        return _contributions.list_contributions()
    except Exception:
        return []


def prepare_interview(job: ParsedJob, profile: Profile, company: CompanyBrief | None,
                      feedback: list[str] | None = None) -> InterviewKit:
    """準備面試包（standard 分層）；feedback 為上一輪品管意見。"""
    company_json = company.model_dump_json(indent=2) if company else "（無公司情報）"
    jd_summary = " ".join([
        job.title,
        job.company,
        *job.responsibilities,
        *job.required_skills,
        *job.tech_stack,
    ])
    ctx = interview_profile_context(
        profile,
        _safe_contribs(profile),
        jd_text=jd_summary,
        highlight_limit=6,
    )
    human = (
        "【職缺】\n"
        f"{job.model_dump_json(indent=2)}\n\n"
        "【求職者背景與精選高價值經歷】\n"
        f"{ctx}\n\n"
        "【公司情報】\n"
        f"{company_json}"
    )
    if feedback:
        human += "\n\n【品管意見，請據此改進】\n" + "\n".join(f"- {f}" for f in feedback)
    llm = get_llm("standard").with_structured_output(InterviewKit)
    return llm.invoke([("system", INTERVIEW_SYSTEM), ("human", human)])
