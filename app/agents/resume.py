"""③ 履歷客製 Agent：針對單一職缺改寫履歷。"""
from app.agents.prompt_context import profile_prompt_json
from app.llm import get_llm
from app.models import ParsedJob, Profile, TailoredResume

RESUME_SYSTEM = (
    "你是資深履歷顧問，請依『職缺』與『求職者背景』產出可直接投遞的 ATS-friendly 專業工程師履歷。\n"
    "請嚴格遵守以下輸出規格：\n"
    "1. 資訊架構：依序填寫 header（name、tagline、單行 contact）、summary_paragraphs（2–3 段專業摘要）、"
    "skill_groups（依領域分類核心技術，如 Backend & APIs、Databases、Infrastructure、AI & Automation）、"
    "experience_sections（依公司／職稱／任職期間分組）、projects（依 JD 需要選填相關獨立專案）、education（學歷清單）。\n"
    "2. Bullet 撰寫採 Impact-first：優先『Impact / Problem → Decision / Ownership → Technical Evidence → Measurable Result』，"
    "呈現 Before / After 量化或可靠性改善；一個 bullet 表達一個完整成果，不列流水帳。\n"
    "3. 證據界線：嚴禁捏造求職者沒有的技術或經歷，不可混淆 Design/Implementation/Ownership，不可硬估沒有證據的商業數字。\n"
    "4. 同時填寫 summary（一句話定位）與 bullets（各段核心成果彙整條列），並列出 ats_keywords_hit 與 ats_keywords_missing。"
)


def tailor_resume(job: ParsedJob, profile: Profile, feedback: list[str] | None = None) -> TailoredResume:
    """針對職缺客製履歷（standard 分層）；feedback 為上一輪品管意見。"""
    llm = get_llm("standard").with_structured_output(TailoredResume)
    human = (
        "【職缺】\n"
        f"{job.model_dump_json(indent=2)}\n\n"
        "【求職者背景】\n"
        f"{profile_prompt_json(profile, job=job, include_relevant_raw=True)}"
    )
    if feedback:
        human += "\n\n【品管意見，請據此改進】\n" + "\n".join(f"- {f}" for f in feedback)
    return llm.invoke([("system", RESUME_SYSTEM), ("human", human)])
