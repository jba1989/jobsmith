"""多輪面試模擬 agent：出題 → 逐題即時回饋 → 總評（standard 分層）。

無狀態：對話歷程由前端持有；每次呼叫獨立。
上下文保護：不傾倒整份履歷 raw_text，而是依當下題目、求職者回答與 JD 動態挑選 Top-K 高價值經歷，
讓教練回饋能精準引用求職者真實過往專案做 STAR 改寫與案例專屬的量化評估教學。
"""
import logging
import re

from app import settings
from app.agents.prompt_context import interview_profile_context, select_interview_experiences
from app.intake.jd_formatter import compact_jd_for_interview_rules
from app.llm import get_llm
from app.llm_cli import _schema_instruction
from app.models import (
    AnswerFeedback,
    InterviewQuestion,
    InterviewQuestionList,
    InterviewSummary,
    Profile,
)
from app.store import contributions as _contributions

_MAX_JD_PROMPT_CHARS = 4500

_Q_SYSTEM = (
    "你是資深技術面試官，熟悉台灣求職市場。請依『目標職缺』與『求職者精選高價值經歷』，設計一場面試的題目，"
    "混合技術題、行為題與台灣特有題（自傳定位／期望薪資／為什麼想加入與前三個月交付計畫）。\n"
    "出題原則：\n"
    "1. 題目要具體、有情境深度且可作答，由淺入深；優先從求職者真實做過的高價值專案與目標職缺需求交集切入追問"
    "（例如架構取捨、效能排查方法、跨角色協作衝突、上線風險控管），避免空泛教科書題。\n"
    "2. 每題標註 category（技術 / 行為 / 台灣特有）。"
)

_FB_SYSTEM = (
    "你是一對一資深面試教練。你手上有『目標職缺』、『面試題目』、『求職者的原始回答』，"
    "以及系統從求職者履歷與工作貢獻庫預先篩選出的『候選高價值過往經歷』。\n"
    "你的任務不是給制式評語，而是幫求職者把他的回答升級成『緊扣題目核心、有自己真實戰績佐證、量化評估清楚、可直接開口說』的高分回答。\n\n"
    "【題目相關性最高原則——先對齊題型，嚴禁硬套不相關案例導致答非所問！】\n"
    "- 先判斷這道題目的本質：\n"
    "  1. 『過往經驗／行為專案題』（如：請分享一次解決效能瓶頸／跨角色協作衝突的經驗）：以最契合的 1 個真實專案為主軸，完整展開 STAR。\n"
    "  2. 『假設情境／接手新系統／架構與風險拆解／方法論題』（如：如果要接手這份 JD 的核心系統，你會如何拆解架構與風險？／你會如何設計某系統？）：\n"
    "     - 主幹必須『正面回答題目問的拆解策略與步驟』（保留並深化求職者原回答的方法論，例如高低層次架構盤點、規劃新功能避開既有架構衝突、建立測試護欄確保品質），"
    "嚴禁把整篇回答歪樓變成只講過去某一個單點 Bug（例如題目問接手新系統架構拆解，卻整篇只講修一條 SQL 或某個參數上限 Bug）！\n"
    "     - 過往經歷在這類題的正確用法是『作為每一階段方法論我真的實踐過的 STAR 佐證』：例如講架構梳理與消除衝突時，嵌入過去重構重複邏輯或模組化架構的成果；"
    "講寫測試控管變更風險時，嵌入過去動刀前先建 E2E / Golden Tests 達成零回歸的實績。\n"
    "  3. 『職涯動機／薪資／前三個月計畫題』：正面回答動機、30-60-90 天交付計畫或薪資依據，再點綴 1 個最呼應目標職缺痛點的代表作。\n"
    "- 嚴格篩選候選經歷：候選清單僅供參考；若某筆經歷與『本題問法＋求職者回答切角』不夠相關，請直接捨棄，不要列進 matched_experiences，更不要硬塞進 sample_answer！\n\n"
    "【嚴格禁令——禁止制式空話】\n"
    "- 嚴禁只寫『建議使用 STAR 原則回答』、『依照職場了解與自身專業能力判斷給予回答』、『建議補充量化數據並進行後續評估』這類空泛口號。\n"
    "- sample_answer 嚴禁寫成『我會先講背景、再講行動、最後講量化結果』這種大綱描述，必須寫成第一人稱（我…）可直接對面試官說出口的完整台詞！\n\n"
    "【請依序產出以下欄位（全程繁體中文）】\n"
    "1. score（0-100）：依切題度、方法論或案例邏輯深度、是否展現專業判斷與取捨（Trade-off）、是否有具體量化評估誠實給分。\n"
    "2. strengths（2-3 點）：肯定求職者原回答中切題的專業判斷、架構思路或已提到的實務亮點。\n"
    "3. matched_experiences（1-2 點）：只挑與『本題問法＋求職者回答思路』真正契合的履歷／貢獻庫經歷"
    "（寫明『公司／專案：核心行動與既有成果』，並說明它適合用來佐證求職者回答中的哪個論點）。\n"
    "4. improvements（2-3 點，具體可照做）：對照求職者原回答指出哪裡還停留在抽象原則或少了哪塊風險考量，"
    "並具體告訴他如何把上述相符經歷嵌入作為實證。\n"
    "5. quantification_guide（緊扣本題情境的量化數據與評估教學，必填）：\n"
    "   - 先明確說明：『針對這題與你回答的切角，面試官具體想聽到的量化數據是什麼？』指標必須完全貼合本題情境！"
    "（例如：若是系統接手／架構拆解與測試護欄題，應講『核心高風險路徑涵蓋率、重複商業邏輯消除 %、動刀前 Golden Tests / E2E 覆蓋組數與上線零回歸、理順架構後新功能開發工時縮短 %』；"
    "若是資料庫／API 效能題才講 p90/p95 延遲與查詢次數；若是 AI 導入題則講評估集準確率、延遲與成本）。\n"
    "   - 再具體示範：『像你回答的這個情境，該怎麼做量化評估？』教求職者如何設定 Baseline、用什麼方法量測與驗收，"
    "以及沒有直接營收數字時如何用『工程／營運代理指標（Proxy Metrics）』自然講出說服力。\n"
    "6. sample_answer（緊扣題目的 STAR 個人化改寫示範）：\n"
    "   - 必須正面回答題目！保留求職者原回答的核心思路，並自然融入 matched_experiences 作為實戰證據，以第一人稱分段標示：\n"
    "     【S 情境】（過往專案題寫專案背景；假設／接手架構題寫接手該 JD 核心系統面臨的業務複雜度與既有架構耦合情境）\n"
    "     【T 任務與挑戰】（這題要達成的核心目標與不能踩的風險底線，如不中斷線上服務、避免新舊架構衝突）\n"
    "     【A 我的判斷與關鍵行動】（分步展開求職者的拆解方法，並在關鍵步驟嵌入過往真實專案做法當證據）\n"
    "     【R 量化成果與驗收標準】（過往實踐這套方法拿到的真實量化成果 ＋ 接手貴公司系統後會用哪些量化指標驗收）\n"
    "   - 證據界線：優先引用履歷與高價值經歷已有的真實數字；若需示範原履歷未記載的延伸量化指標，"
    "必須以 `[可替換為你的實際數字，例如：每週省下約 X 小時人工核對]` 標示，嚴禁憑空捏造假數據。"
)

_SUM_SYSTEM = (
    "你是資深面試教練。看完整場面試逐字與求職者的高價值經歷後，給出具體總評：\n"
    "- overall_score（0-100）\n"
    "- summary（整體表現診斷：點出求職者在專業判斷、案例運用與量化表達上的實際表現，避免空泛鼓勵）\n"
    "- advice（接下來最該補強的 3 點具體行動建議：包含哪幾題其實可以搬出求職者履歷上的哪個高價值專案，以及下次如何把量化基準與評估方法講清楚）。繁中。"
)


def _is_demo_profile(profile: Profile) -> bool:
    return profile.name.strip() == "陳小安" and "三年經驗的 Python 後端工程師" in (profile.summary or "")


def _safe_contributions(profile: Profile) -> list[dict]:
    if _is_demo_profile(profile):
        return []
    try:
        return _contributions.list_contributions()
    except Exception:
        return []


def _compact_jd(jd: str) -> str:
    cleaned = compact_jd_for_interview_rules(jd or "", max_chars=_MAX_JD_PROMPT_CHARS)
    return cleaned or (jd or "").strip()[:_MAX_JD_PROMPT_CHARS]


def _profile_focus(profile: Profile) -> str:
    skills = [s for s in (profile.skills or []) if str(s).strip()]
    if skills:
        return "、".join(skills[:3])
    return profile.summary or "你的主要經驗"


def _fallback_questions(jd: str, profile: Profile, n: int) -> list[InterviewQuestion]:
    focus = _profile_focus(profile)
    role = (profile.preferred_roles or [profile.summary or "這個職缺"])[0]
    questions = [
        InterviewQuestion(category="技術", question=f"請用一個實際專案說明你如何運用 {focus} 解決問題。"),
        InterviewQuestion(category="技術", question="如果要接手這份 JD 的核心系統，你會如何拆解架構與風險？"),
        InterviewQuestion(category="行為", question="請描述一次你和不同角色協作、遇到分歧並完成交付的經驗。"),
        InterviewQuestion(category="行為", question="遇到時程很趕但品質不能降低時，你會如何取捨與溝通？"),
        InterviewQuestion(category="台灣特有", question=f"你為什麼想應徵 {role}，以及你期待在前三個月交付什麼成果？"),
        InterviewQuestion(category="台灣特有", question="你的期望薪資與可到職時間為何？請說明你的依據。"),
    ]
    if jd and "rag" in jd.lower():
        questions.insert(1, InterviewQuestion(
            category="技術",
            question="請說明你會如何設計 RAG 的資料切分、檢索評估與 hallucination 防護。",
        ))
    return questions[:max(1, n)]


def _format_card_brief(card: dict) -> str:
    head = "｜".join(p for p in (card.get("company"), card.get("title")) if p)
    metrics = str(card.get("result_metrics") or "").strip()
    action = str(card.get("action") or "").strip()
    detail = metrics or action
    return f"{head}（{detail}）" if detail else head


def _clean_sentence(text: str) -> str:
    return (text or "").strip().rstrip("。；;，, ")


def _is_strategy_question(question: str) -> bool:
    q = (question or "").casefold()
    return any(
        k in q
        for k in ("如果要", "若要", "接手", "如何拆解", "你會如何", "你會怎麼", "怎麼設計", "如何設計", "如何規劃", "前三個月")
    )


def _fallback_quant_guide(question: str, answer: str, top_card: dict | None) -> str:
    qa_blob = f"{question or ''} {answer or ''}".casefold()
    # 先依「題目與求職者的回答切角」決定量化指標類型，避免被卡片內的技術字眼帶偏
    if _is_strategy_question(question) and any(k in qa_blob for k in ("架構", "拆解", "接手", "核心系統", "新功能", "測試")):
        return (
            "【建議提供的量化數據】① 架構收斂與耦合度指標（例如盤點出前 20% 高風險核心路徑、消除多少 % 的重複商業邏輯）"
            " ② 變更安全護欄指標（動刀新功能前為核心路徑補齊幾組 Golden Tests / E2E 測試、上線後維持 0 回歸事故）"
            " ③ 理順架構後的交付效率指標（新功能／新模組開發週期或 CI 驗證耗時縮短多少 %）。\n"
            "【這類情境怎麼做量化評估】接手初期先盤點高變更頻率／高故障模組作為 Baseline，記錄改動前的測試覆蓋與平均交付工時；"
            "在補上測試護欄與模組邊界重構後，對比新需求交付時間（如從 4 小時降至 1 小時）與上線變更失敗率（Change Failure Rate）。"
        )
    blob = " ".join([
        qa_blob,
        str((top_card or {}).get("title") or ""),
        str((top_card or {}).get("result_metrics") or ""),
    ]).casefold()
    if any(k in qa_blob for k in ("sql", "postgres", "mysql", "查詢", "延遲", "效能", "latency", "api", "快取", "bom")) or (
        not _is_strategy_question(question) and any(k in blob for k in ("sql", "postgres", "查詢", "延遲", "毫秒"))
    ):
        return (
            "【建議提供的量化數據】① 回應時間分位數（如 p90 / p95 由幾秒降至幾毫秒）② 單次請求的 SQL 查詢次數或中間掃描資料列數"
            " ③ 資源消耗改善（如 temp disk 空間、CPU/記憶體峰值或錯誤率）。\n"
            "【這類案例怎麼做量化評估】先用 EXPLAIN (ANALYZE, BUFFERS) 或 APM 記錄改版前同條件 Baseline，"
            "上線或壓測後對比相同查詢參數的延遲與掃描列數，並加上 N 組 Golden Tests 逐欄比對確保零回歸。"
        )
    if any(k in blob for k in ("ci", "測試", "部署", "自動化", "表單", "流程", "工時", "效率")):
        return (
            "【建議提供的量化數據】① 單次執行或開發耗時的前後對比（如從幾分鐘／小時縮短至幾秒／小時，降幅 %）"
            " ② 團隊每週觸發頻率換算節省的總人時 ③ 覆蓋範圍（如支援幾種表單、幾條核心流程或降低多少回歸缺陷）。\n"
            "【這類案例怎麼做量化評估】先抽樣統計改版前平均單次耗時（或 CI p50/p90 時間分布）作為 Baseline，"
            "改版後以相同規模任務重測並乘上團隊每週執行次數，就能算出具體且面試官可驗證的效率收益。"
        )
    if any(k in blob for k in ("ai", "llm", "rag", "模型", "辨識", "grading", "mcp")):
        return (
            "【建議提供的量化數據】① 評估資料集上的準確率／召回率（如達 X%）② 單次推論延遲（秒）與單筆成本"
            " ③ 導入後減少的人工覆核時間或支援的業務規模。\n"
            "【這類案例怎麼做量化評估】準備一組標註好的代表性測試集（Golden Dataset），橫向比較候選模型在準確率、"
            "p90 延遲與成本三個維度的表現，說明為何選定該切點，而非只說『效果不錯』。"
        )
    return (
        "【建議提供的量化數據】① 規模指標（資料筆數、每日請求量、跨幾個部門／客戶／院區）"
        " ② 前後改善幅度（處理時間、錯誤率、人工介入次數的 Before → After）③ 穩定性驗收指標（如零回歸、SLA 達成率）。\n"
        "【這類案例怎麼做量化評估】若沒有直接營收數字，可用『工程／營運代理指標』評估：先定義改善前 Baseline"
        "（例如原本人工處理一筆要 20 分鐘、每週發生幾次），再對照新方案上線後的實際耗時與事故率變化。"
    )


def _fallback_feedback(
    question: str,
    answer: str,
    profile: Profile,
    jd: str = "",
    *,
    reason: str = "",
) -> AnswerFeedback:
    text = (answer or "").strip()
    skill_hits = [s for s in (profile.skills or []) if str(s).lower() in text.lower()]
    has_metric = bool(re.search(r"\d+(?:\.\d+)?\s*(?:%|％|倍|人|天|週|月|年|ms|毫秒|秒|小時|分鐘|萬|筆)?", text))
    has_context = len(text) >= 40
    score = 50 + (15 if has_context else 0) + (15 if has_metric else 0) + min(15, 5 * len(skill_hits))
    score = max(35, min(88, score))

    matched_cards = select_interview_experiences(
        profile,
        _safe_contributions(profile),
        jd_text=jd,
        question=question,
        answer=text,
        limit=2,
    )
    top_card = matched_cards[0] if matched_cards else None
    second_card = matched_cards[1] if len(matched_cards) > 1 else None
    matched_experiences = [_format_card_brief(c) for c in matched_cards if _format_card_brief(c)]

    strengths = []
    if has_context:
        strengths.append("回答已提出你的處理脈絡與基本判斷，面試官能看出你的思考方向。")
    if has_metric:
        strengths.append("回答中已帶入量化線索，有助於建立成果可信度。")
    if skill_hits:
        strengths.append("有連結到你的核心技術棧：" + "、".join(skill_hits[:3]))
    if not strengths:
        strengths.append("已針對題目正面作答，接下來可把抽象觀點換成你做過的具體專案證據。")

    is_strategy = _is_strategy_question(question)
    if top_card and is_strategy:
        card_label = "｜".join(p for p in (top_card.get("company"), top_card.get("title")) if p)
        card_result = _clean_sentence(str(top_card.get("result_metrics") or top_card.get("action") or ""))
        second_proof = ""
        if second_card:
            sec_label = "｜".join(p for p in (second_card.get("company"), second_card.get("title")) if p)
            sec_res = _clean_sentence(str(second_card.get("result_metrics") or ""))
            second_proof = f"；在品質與測試防護上，我也曾執行「{sec_label}」（{sec_res}）" if sec_res else f"；並結合我在「{sec_label}」建立品質護欄的經驗"
        improvements = [
            f"這題屬於「策略與架構拆解題」，主軸應保留你提出的分層拆解步驟，再把「{card_label}」當作你實踐過這套方法的證據嵌入，而非只單講舊案。",
            "補上接手後每個階段的具體風險驗證指標（如動刀前先鎖定哪些高風險路徑補齊測試、如何量化零回歸與交付效率提升）。",
        ]
        core_view = _clean_sentence(text[:110]) if text else "先做高低層次架構盤點，再建立測試護欄推進新功能"
        sample_answer = (
            f"【S 情境】如果接手這份職缺的核心系統，面對既有跨模組商業邏輯與持續交付新功能的壓力，"
            "最常見的風險是在未釐清隱性耦合前就直接動刀，造成線上回歸。\n"
            f"【T 任務與挑戰】因此我的目標會是先建立清晰的系統邊界與風險熱點地圖，確保新功能規劃不與既有架構衝突，並在品質可控的前提下穩定迭代。\n"
            f"【A 我的判斷與關鍵行動】我會分三步推進（延續我「{core_view}」的做法）："
            "第一，透過 AI 輔助與程式碼／資料流盤點，從高層次（服務邊界與外部依賴）到低層次（高耦合模組與資料庫熱點）標出風險區；"
            "第二，在規劃新功能前先為關鍵路徑補上 Golden Tests / E2E 迴歸測試鎖住既有行為；"
            f"第三，針對高重複或高耦合區塊做漸進式模組收斂——這套方法我過去在「{card_label}」實踐過{second_proof}。\n"
            f"【R 量化成果與對貴公司的價值】過去我用這套『先盤點邊界、補測試護欄、再重構演進』的流程，曾達成：{card_result}。"
            "接手貴公司系統後，我也會以『關鍵路徑測試覆蓋、上線零回歸事故、以及後續新功能交付週期縮短幅度』作為具體量化驗收指標。"
        )
    elif top_card:
        card_label = "｜".join(p for p in (top_card.get("company"), top_card.get("title")) if p)
        improvements = [
            f"避免只停留在通則描述，建議直接把你在「{card_label}」的實戰案例接進回答當證據。",
            "補上當時面臨的限制與你的關鍵技術／流程取捨（為什麼選這個做法、不選另一個做法），突顯資深判斷力。",
        ]
        card_action = _clean_sentence(str(top_card.get("action") or "拆解瓶頸並主導關鍵架構與流程調整"))
        card_result = _clean_sentence(str(top_card.get("result_metrics") or "[可替換為你的實際數字，例如：處理耗時降低 X%、零回歸上線]"))
        core_view = _clean_sentence(text[:90]) if text else "先釐清核心限制再做可驗證的工程取捨"
        sample_answer = (
            f"【S 情境】延續我剛才提到「{core_view}」的想法，過去我在 {top_card.get('company') or '過往專案'} "
            f"處理「{top_card.get('title')}」時，就遇過高度相關的挑戰。\n"
            "【T 任務與挑戰】當時必須在不影響既有線上服務穩定度與正確性的前提下，解決核心問題並讓團隊可持續維護。\n"
            f"【A 我的判斷與關鍵行動】我先定位根因與風險邊界，接著採取：{card_action}；同時補上自動化驗證確保修改前後輸出一致。\n"
            f"【R 量化成果與對貴公司的價值】最終達成：{card_result}。未來若在貴公司面對類似情境，"
            "我也會用同樣『先立基準量測、再做低風險高槓桿改動』的方式交付可量化的成果。"
        )
    else:
        exp_hint = _clean_sentence((profile.experiences or [profile.summary or "你最有代表性的專案"])[0][:80])
        improvements = [
            f"建議把回答中的原則性說法，綁定到你履歷中的具體經歷（例如：{exp_hint}）。",
            "補上『改善前基準（Baseline）→ 你的關鍵決策 → 改善後數字與驗證方式』，讓面試官聽出你的實戰深度。",
        ]
        sample_answer = (
            f"【S 情境】針對「{question[:40]}」，以我過往執行「{exp_hint}」的經驗來說，當時團隊面臨時效與穩定性的雙重壓力。\n"
            "【T 任務與挑戰】我負責釐清真正的關鍵限制，並在有限時間內交付不會造成線上回歸的解法。\n"
            "【A 我的判斷與關鍵行動】我先建立改善前的量測基準，拆出影響最大的核心路徑優先處理，並設定自動化測試把關邊界條件。\n"
            "【R 量化成果與對貴公司的價值】改版後將處理耗時由 `[原基準，如 X 秒/小時]` 降至 `[新結果，如 Y 毫秒/分鐘]`，"
            "且上線後維持 `[如：零重大事故 / 錯誤率下降 Z%]`。"
        )

    return AnswerFeedback(
        feedback_mode="fallback",
        fallback_reason=reason[:240],
        score=score,
        strengths=strengths,
        improvements=improvements,
        matched_experiences=matched_experiences,
        quantification_guide=_fallback_quant_guide(question, text, top_card),
        sample_answer=sample_answer,
    )


def _fallback_summary(transcript: list[dict]) -> InterviewSummary:
    answers = [str(t.get("answer", "")).strip() for t in transcript]
    avg_len = sum(len(a) for a in answers) / max(1, len(answers))
    score = 58 + (12 if avg_len >= 40 else 0) + (8 if any(re.search(r"\d", a) for a in answers) else 0)
    score = max(45, min(82, round(score)))
    return InterviewSummary(
        overall_score=score,
        summary="AI 面試總評暫時無法產生完整結構化回覆，已改用保守備援總評。你的回答可用，但仍需要補強具體情境、行動細節與量化成果。",
        advice=[
            "每題用 STAR 結構回答，避免只描述職責。",
            "準備 2-3 個可量化的專案成果。",
            "把回答連回目標職缺的核心技能與業務情境。",
        ],
    )


def _unusable_feedback(result: AnswerFeedback, answer: str) -> bool:
    text = (answer or "").strip()
    return len(text) >= 20 and result.score <= 0


def _unusable_summary(result: InterviewSummary, transcript: list[dict]) -> bool:
    has_answer = any(str(t.get("answer", "")).strip() for t in transcript)
    return has_answer and result.overall_score <= 0 and not result.summary.strip() and not result.advice


def generate_questions(jd: str, profile: Profile, n: int = 6) -> list[InterviewQuestion]:
    ctx = interview_profile_context(
        profile,
        _safe_contributions(profile),
        jd_text=jd,
        highlight_limit=5,
    )
    human = (
        f"【目標職缺】\n{_compact_jd(jd)}\n\n"
        f"【求職者背景與精選高價值經歷（已排除原始長文雜訊）】\n{ctx}\n\n"
        f"請設計 {n} 題面試題。"
    )
    try:
        llm = get_llm("standard").with_structured_output(InterviewQuestionList)
        out = llm.invoke([("system", _Q_SYSTEM), ("human", human)])
    except Exception as exc:
        logging.getLogger("uvicorn.error").warning(
            "interview_sim.generate_questions fallback (backend=%s): %s",
            settings.current_backend(),
            exc,
        )
        return _fallback_questions(jd, profile, n)
    if not out.items:
        return _fallback_questions(jd, profile, n)
    return out.items[:n]


def build_evaluate_prompt(
    question: str,
    answer: str,
    jd: str,
    profile: Profile,
    *,
    raw_jd_chars: int | None = None,
) -> tuple[str, str, dict]:
    """組裝單題評分實際送給模型的 (system, human, prompt_snapshot)，供前端透明觀測字數與內容。"""
    contribs = _safe_contributions(profile)
    ctx = interview_profile_context(
        profile,
        contribs,
        jd_text=jd,
        question=question,
        answer=answer,
        highlight_limit=4,
    )
    jd_sent = _compact_jd(jd)
    human = (
        f"【目標職缺】\n{jd_sent}\n\n"
        f"【面試題目】\n{question}\n\n"
        f"【求職者的原始回答】\n{answer}\n\n"
        f"【求職者背景與本題精選高價值過往經歷】\n{ctx}"
    )
    schema_chars = len(_schema_instruction(AnswerFeedback))
    orig_jd_len = raw_jd_chars if raw_jd_chars is not None else len((jd or "").strip())
    snapshot = {
        "system_chars": len(_FB_SYSTEM),
        "jd_original_chars": orig_jd_len,
        "jd_sent_chars": len(jd_sent),
        "question_answer_chars": len(question or "") + len(answer or ""),
        "context_chars": len(ctx),
        "profile_raw_chars": len(profile.raw_text or ""),
        "schema_chars": schema_chars,
        "total_prompt_chars": len(_FB_SYSTEM) + len(human) + schema_chars,
        "system_prompt": _FB_SYSTEM,
        "human_prompt": human,
    }
    return _FB_SYSTEM, human, snapshot


def evaluate_answer_with_debug(
    question: str,
    answer: str,
    jd: str,
    profile: Profile,
    *,
    raw_jd_chars: int | None = None,
) -> tuple[AnswerFeedback, dict]:
    sys_prompt, human, snapshot = build_evaluate_prompt(
        question,
        answer,
        jd,
        profile,
        raw_jd_chars=raw_jd_chars,
    )
    try:
        llm = get_llm("standard").with_structured_output(AnswerFeedback)
        result = llm.invoke([("system", sys_prompt), ("human", human)])
    except Exception as exc:
        logging.getLogger("uvicorn.error").warning(
            "interview_sim.evaluate_answer fallback (backend=%s): %s",
            settings.current_backend(),
            exc,
        )
        return _fallback_feedback(question, answer, profile, jd=jd_from_snapshot(jd, snapshot), reason=str(exc)), snapshot
    if _unusable_feedback(result, answer):
        return (
            _fallback_feedback(
                question,
                answer,
                profile,
                jd=jd_from_snapshot(jd, snapshot),
                reason="模型回傳空白或無效評分，已切換至本機備援回饋",
            ),
            snapshot,
        )
    result.feedback_mode = "ai"
    result.fallback_reason = ""
    return result, snapshot


def jd_from_snapshot(raw_jd: str, snapshot: dict) -> str:
    return raw_jd or ""


def evaluate_answer(question: str, answer: str, jd: str, profile: Profile) -> AnswerFeedback:
    fb, _ = evaluate_answer_with_debug(question, answer, jd, profile)
    return fb


def summarize(jd: str, transcript: list[dict], profile: Profile | None = None) -> InterviewSummary:
    body = "\n\n".join(
        f"Q: {t.get('question', '')}\nA: {t.get('answer', '')}" for t in transcript)
    human = f"【目標職缺】\n{_compact_jd(jd)}\n\n【面試逐字】\n{body}"
    if profile is not None:
        ctx = interview_profile_context(
            profile,
            _safe_contributions(profile),
            jd_text=jd,
            answer=body[:1200],
            highlight_limit=5,
        )
        human += f"\n\n【求職者可運用的高價值經歷】\n{ctx}"
    try:
        llm = get_llm("standard").with_structured_output(InterviewSummary)
        result = llm.invoke([("system", _SUM_SYSTEM), ("human", human)])
    except Exception:
        return _fallback_summary(transcript)
    if _unusable_summary(result, transcript):
        return _fallback_summary(transcript)
    return result
