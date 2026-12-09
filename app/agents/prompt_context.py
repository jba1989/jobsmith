"""共用 prompt 上下文：避免每個 agent 重複吞下完整履歷原文。"""
from __future__ import annotations

import json
import re

from app.models import ParsedJob, Profile

_MAX_EVIDENCE_CHARS = 6000
_MAX_FALLBACK_CHARS = 4000


def _resume_lines(raw_text: str) -> list[str]:
    """把履歷原文切成可排序的證據行；過長單行再依句號切分。"""
    raw_lines = [line.strip() for line in re.split(r"[\r\n]+", raw_text) if line.strip()]
    if len(raw_lines) <= 1 and raw_lines and len(raw_lines[0]) > 500:
        raw_lines = [
            part.strip()
            for part in re.split(r"(?<=[。！？.!?；;])\s*", raw_lines[0])
            if part.strip()
        ]
    seen: set[str] = set()
    out: list[str] = []
    for line in raw_lines:
        compact = re.sub(r"\s+", " ", line)
        key = compact.casefold()
        if key not in seen:
            seen.add(key)
            out.append(compact)
    return out


def _job_terms(job: ParsedJob) -> set[str]:
    phrases = [
        job.title,
        *job.required_skills,
        *job.tech_stack,
        *job.nice_to_have,
    ]
    terms: set[str] = set()
    for phrase in phrases:
        value = phrase.strip().casefold()
        if not value:
            continue
        terms.add(value)
        terms.update(
            token for token in re.findall(r"[a-z0-9+#.-]{2,}", value)
            if len(token) >= 2
        )
    return terms


def relevant_resume_evidence(
    raw_text: str,
    job: ParsedJob,
    max_chars: int = _MAX_EVIDENCE_CHARS,
) -> str:
    """挑出與 JD 最相關、具數字成果的原文行，並維持履歷原順序。

    這不是摘要模型呼叫：純本機排序，既保留不可捏造的原始證據，也避免把整份 raw_text
    在匹配、履歷、求職信與面試四個 prompt 中重複傳送。
    """
    lines = _resume_lines(raw_text)
    if not lines or max_chars <= 0:
        return ""
    terms = _job_terms(job)
    ranked: list[tuple[int, int, str]] = []
    for index, line in enumerate(lines):
        folded = line.casefold()
        score = sum(4 for term in terms if term in folded)
        if re.search(r"\d", line):
            score += 2
        if any(mark in folded for mark in ("%", "提升", "降低", "節省", "成長", "built", "led", "improved")):
            score += 1
        ranked.append((score, index, line))

    relevant = [item for item in ranked if item[0] > 0]
    if not relevant:
        relevant = ranked[:20]
    # 先取高相關行，再恢復原始順序，讓模型仍看得懂經歷脈絡。
    chosen: list[tuple[int, str]] = []
    used = 0
    for _, index, line in sorted(relevant, key=lambda item: (-item[0], item[1])):
        cost = len(line) + 1
        if chosen and used + cost > max_chars:
            continue
        chosen.append((index, line[:max_chars]))
        used += min(cost, max_chars)
        if used >= max_chars:
            break
    return "\n".join(line for _, line in sorted(chosen))[:max_chars]


def profile_prompt_json(
    profile: Profile,
    *,
    job: ParsedJob | None = None,
    include_relevant_raw: bool = False,
) -> str:
    """輸出 prompt 用精簡 Profile JSON。

    正常情況排除 raw_text、parse_degraded 與已獨立管理的 experience_highlights；履歷客製只附 JD 相關證據。
    若結構化解析幾乎沒有內容，才附一小段原文後備，避免降級 Profile 完全失去求職者資訊。
    """
    data = profile.model_dump(
        exclude={"raw_text", "parse_degraded", "experience_highlights"},
        exclude_none=True,
    )
    if include_relevant_raw and job is not None and profile.raw_text:
        evidence = relevant_resume_evidence(profile.raw_text, job)
        if evidence:
            data["relevant_resume_evidence"] = evidence
    elif not profile.skills and not profile.experiences and profile.raw_text:
        data["resume_excerpt"] = profile.raw_text.strip()[:_MAX_FALLBACK_CHARS]
    return json.dumps(data, ensure_ascii=False, indent=2)


def select_relevant_contributions(
    job: ParsedJob,
    items: list[dict],
    limit: int = 8,
) -> list[dict]:
    """依職缺關鍵字與價值評分 (5→1) 挑出最相符的高價值工作貢獻。"""
    if not items or limit <= 0:
        return []
    terms = _job_terms(job)
    scored: list[tuple[int, int, int, int, dict]] = []
    for idx, item in enumerate(items):
        skills_text = " ".join(str(s) for s in (item.get("skills") or [])).casefold()
        body_text = " ".join([
            str(item.get("title") or ""),
            str(item.get("impact") or ""),
            str(item.get("project") or ""),
            " ".join(str(c) for c in (item.get("categories") or [])),
        ]).casefold()
        skill_hits = sum(5 for t in terms if t in skills_text)
        body_hits = sum(3 for t in terms if t in body_text)
        relevance = skill_hits + body_hits
        value = int(item.get("value") or 0)
        senior = 1 if item.get("senior_story") else 0
        # 價值權重 (value * 6) 與職缺關聯度並行，避免低價值 (1★-2★) 僅因關鍵字命中而擠掉 4★-5★ 核心戰績
        combined = (value * 6) + relevance + (2 if senior else 0)
        scored.append((-combined, -value, -relevance, -senior, idx, item))
    scored.sort(key=lambda row: row[:5])
    return [row[5] for row in scored[:limit]]


def contributions_prompt_json(
    job: ParsedJob,
    items: list[dict],
    limit: int = 8,
) -> str:
    """將篩選後的高價值工作貢獻精簡序列化為履歷客製 prompt 上下文。"""
    selected = select_relevant_contributions(job, items, limit=limit)
    if not selected:
        return ""
    compact: list[dict] = []
    for item in selected:
        entry: dict = {
            "company": item.get("company", ""),
            "project": item.get("project", ""),
            "value": item.get("value", 3),
            "title": item.get("title", ""),
        }
        if item.get("impact"):
            entry["impact"] = item["impact"]
        if item.get("categories"):
            entry["categories"] = item["categories"]
        if item.get("skills"):
            entry["skills"] = item["skills"]
        story = item.get("story")
        if isinstance(story, dict) and story.get("summary"):
            entry["story_summary"] = str(story["summary"])[:400]
        compact.append(entry)
    return json.dumps(compact, ensure_ascii=False, indent=2)


_INTERVIEW_STOP_TOKENS = frozenset({
    "的", "了", "與", "及", "在", "是", "有", "我", "你", "我們", "公司", "這個", "一個",
    "如何", "請問", "說明", "可以", "什麼", "以及", "進行", "透過", "使用", "負責", "工作",
    "經驗", "專案", "系統", "開發", "工程師", "團隊",
})


def _extract_match_terms(text: str, *, max_terms: int = 80) -> set[str]:
    """從中英混合文字（JD、題目、求職者回答）抽取比對詞元，含英文技術詞、關鍵數字與 2-3 字中文關鍵片語。"""
    lowered = (text or "").casefold()
    if not lowered.strip():
        return set()
    terms: set[str] = set()
    for num in re.findall(r"\d+(?:\.\d+)?%?", lowered):
        cleaned_num = num.replace(",", "")
        if len(cleaned_num) >= 2:
            terms.add(cleaned_num)
    for tok in re.findall(r"[a-z0-9+#.-]{2,}", lowered):
        cleaned = tok.strip(".-")
        if len(cleaned) >= 2 and cleaned not in {"http", "https", "www", "com"}:
            terms.add(cleaned)
    for chunk in re.findall(r"[\u4e00-\u9fff]{2,}", lowered):
        if chunk in _INTERVIEW_STOP_TOKENS:
            continue
        if len(chunk) <= 3:
            terms.add(chunk)
        else:
            for idx in range(len(chunk) - 1):
                bi = chunk[idx:idx + 2]
                if bi not in _INTERVIEW_STOP_TOKENS:
                    terms.add(bi)
                if len(terms) >= max_terms:
                    break
        if len(terms) >= max_terms:
            break
    return terms


def _norm_company(raw: str) -> str:
    lowered = re.sub(r"\b(inc|ltd|corp|co|company|taiwan)\b|[.,，、()（）]", " ", (raw or "").casefold())
    return re.sub(r"\s+", " ", lowered).strip()


def _card_tokens(card: dict) -> set[str]:
    blob = " ".join([
        str(card.get("project") or ""),
        str(card.get("title") or ""),
        str(card.get("situation_task") or ""),
        str(card.get("action") or ""),
        str(card.get("result_metrics") or ""),
        " ".join(str(s) for s in (card.get("skills") or [])),
    ])
    return _extract_match_terms(blob, max_terms=120)


def _is_duplicate_card(card: dict, existing_cards: list[tuple[str, set[str], set[str]]]) -> bool:
    comp = _norm_company(str(card.get("company") or ""))
    title_toks = _extract_match_terms(str(card.get("title") or ""), max_terms=40)
    body_toks = _card_tokens(card)
    generic_skills = {str(s).casefold() for s in (card.get("skills") or [])}
    specific_toks = body_toks - generic_skills

    for prev_comp, prev_title_toks, prev_body_toks in existing_cards:
        if body_toks and prev_body_toks:
            if len(body_toks & prev_body_toks) / max(1, min(len(body_toks), len(prev_body_toks))) >= 0.55:
                return True
        same_company = bool(comp and prev_comp and (comp in prev_comp or prev_comp in comp))
        if same_company:
            if title_toks and prev_title_toks:
                if len(title_toks & prev_title_toks) / max(1, min(len(title_toks), len(prev_title_toks))) >= 0.4:
                    return True
            shared_specific = specific_toks & prev_body_toks
            if len(shared_specific) >= 3 or any(re.search(r"\d{2,}", t) for t in shared_specific):
                return True
    return False


def select_interview_experiences(
    profile: Profile,
    contributions: list[dict] | None = None,
    *,
    jd_text: str = "",
    question: str = "",
    answer: str = "",
    limit: int = 4,
    min_value: int = 3,
) -> list[dict]:
    """從工作貢獻庫與履歷預提煉的高價值經歷中，挑出最契合『當下題目＋求職者回答＋職缺』的 3-5 筆素材。

    - 自動過濾低價值日常維護（value < min_value，如 1★-2★ 瑣碎紀錄）。
    - 合併去重工作貢獻庫與履歷 highlights（同案例優先保留含 story/qa 的工作貢獻庫版本）。
    - 嚴格限制筆數與欄位長度，避免過往經歷塞爆 context window。
    """
    if limit <= 0:
        return []
    from app.agents.resume_eval import ensure_experience_highlights

    ensure_experience_highlights(profile)
    pool: list[dict] = []
    seen_cards: list[tuple[str, set[str], set[str]]] = []

    # 1. 先納入高價值工作貢獻庫（含更完整的 senior story / trade-off QA）
    for item in contributions or []:
        val = int(item.get("value") or 0)
        if val < min_value:
            continue
        story = item.get("story") if isinstance(item.get("story"), dict) else {}
        card: dict = {
            "source": "工作貢獻庫",
            "company": str(item.get("company") or "").strip(),
            "role": str(item.get("role") or "").strip(),
            "project": str(item.get("project") or "").strip(),
            "title": str(item.get("title") or "").strip()[:100],
            "value": val,
            "senior_story": bool(item.get("senior_story")),
            "categories": [str(c).strip() for c in (item.get("categories") or []) if str(c).strip()][:4],
            "action": str((story or {}).get("summary") or "")[:260],
            "result_metrics": str(item.get("impact") or "")[:220],
            "skills": [str(s).strip() for s in (item.get("skills") or []) if str(s).strip()][:6],
        }
        qa = str((story or {}).get("qa") or "").strip()
        if qa:
            card["tradeoff_note"] = qa[:180]
        if not card["title"]:
            continue
        seen_cards.append((
            _norm_company(card["company"]),
            _extract_match_terms(card["title"], max_terms=40),
            _card_tokens(card),
        ))
        pool.append(card)

    # 2. 再納入履歷匯入時提煉的 experience_highlights（去重已出現在貢獻庫的同一戰績）
    for hl in profile.experience_highlights or []:
        if hl.value < min_value:
            continue
        card = {
            "source": "履歷代表經歷",
            "company": hl.company.strip(),
            "role": hl.role.strip(),
            "title": hl.title.strip()[:100],
            "value": hl.value,
            "senior_story": hl.value >= 4,
            "situation_task": hl.situation_task.strip()[:120],
            "action": hl.action.strip()[:240],
            "result_metrics": hl.result_metrics.strip()[:200],
            "skills": [s.strip() for s in (hl.skills or []) if s.strip()][:6],
        }
        if not (card["title"] or card["action"] or card["result_metrics"]):
            continue
        if _is_duplicate_card(card, seen_cards):
            continue
        seen_cards.append((
            _norm_company(card["company"]),
            _extract_match_terms(card["title"], max_terms=40),
            _card_tokens(card),
        ))
        pool.append(card)

    if not pool:
        return []

    answer_terms = _extract_match_terms(answer, max_terms=60)
    question_terms = _extract_match_terms(question, max_terms=50)
    jd_terms = _extract_match_terms(jd_text, max_terms=60)
    q_lower = (question or "").casefold()
    qa_lower = f"{question or ''} {answer or ''}".casefold()

    wants_arch = any(
        k in qa_lower
        for k in ("架構", "拆解", "接手", "核心系統", "模組", "設計", "重構", "新功能", "耦合", "architecture", "design")
    )
    wants_testing = any(
        k in qa_lower
        for k in ("測試", "品質", "回歸", "穩定", "驗證", "e2e", "ci", "test", "coverage")
    )
    wants_ai = any(
        k in qa_lower
        for k in ("ai", "llm", "rag", "agent", "模型", "mcp", "智慧")
    )
    wants_collab = any(
        k in q_lower
        for k in ("協作", "溝通", "跨部門", "分歧", "團隊", "客戶", "stakeholder", "team")
    )
    wants_incident_or_perf = any(
        k in qa_lower
        for k in ("時程", "緊急", "事故", "止血", "瓶頸", "延遲", "效能", "慢", "查詢", "併發", "incident", "deadline", "latency")
    )

    scored: list[tuple[int, int, int, dict]] = []
    for idx, card in enumerate(pool):
        cats = [str(c).casefold() for c in (card.get("categories") or [])]
        hay = " ".join([
            str(card.get("company") or ""),
            str(card.get("project") or ""),
            str(card.get("title") or ""),
            " ".join(cats),
            str(card.get("situation_task") or ""),
            str(card.get("action") or ""),
            str(card.get("result_metrics") or ""),
            str(card.get("tradeoff_note") or ""),
            " ".join(card.get("skills") or []),
        ]).casefold()
        ans_hits = sum(6 for t in answer_terms if t in hay)
        q_hits = sum(4 for t in question_terms if t in hay)
        jd_hits = min(14, sum(2 for t in jd_terms if t in hay))
        val = int(card.get("value") or 3)
        has_num = 3 if re.search(r"\d", str(card.get("result_metrics") or "")) else 0
        senior_bonus = 2 if card.get("senior_story") else 0

        intent_bonus = 0
        if wants_arch:
            if any("架構" in c for c in cats) or any(k in hay for k in ("架構", "模組", "重複", "可重用", "重構", "gateway")):
                intent_bonus += 9
            elif any("bug" in c for c in cats) and not wants_incident_or_perf:
                # 純單點參數 Bug 案例在系統架構／接手規劃題降權，避免答非所問
                intent_bonus -= 6
        if wants_testing and (
            any("測試" in c or "ci" in c for c in cats)
            or any(k in hay for k in ("測試", "e2e", "golden", "零回歸", "ci"))
        ):
            intent_bonus += 7
        if wants_ai and any(k in hay for k in ("ai", "mcp", "模型", "llm", "grading")):
            intent_bonus += 8
        if wants_collab and any(k in hay for k in ("院區", "臨床", "同事", "團隊", "人工", "客戶", "跨")):
            intent_bonus += 5
        if wants_incident_or_perf and any(k in hay for k in ("止血", "磁碟", "瓶頸", "500", "race", "batch", "查詢", "毫秒")):
            intent_bonus += 6

        total = (val * 5) + ans_hits + q_hits + jd_hits + has_num + senior_bonus + intent_bonus
        scored.append((-total, -val, idx, card))

    scored.sort(key=lambda row: row[:3])
    cleaned_out: list[dict] = []
    for _, _, _, card in scored[:limit]:
        # 移除空字串欄位，保持 token 最精簡
        compact_card = {k: v for k, v in card.items() if v not in ("", [], None, False)}
        cleaned_out.append(compact_card)
    return cleaned_out


def interview_profile_context(
    profile: Profile,
    contributions: list[dict] | None = None,
    *,
    jd_text: str = "",
    question: str = "",
    answer: str = "",
    highlight_limit: int = 4,
) -> str:
    """產出面試專用的精簡求職者上下文：只給定位摘要與 Top-K 高價值經歷，絕不傾倒整份 raw_text。"""
    selected = select_interview_experiences(
        profile,
        contributions,
        jd_text=jd_text,
        question=question,
        answer=answer,
        limit=highlight_limit,
    )
    overview: dict = {}
    if profile.name:
        overview["name"] = profile.name
    if profile.summary:
        overview["summary"] = profile.summary[:320]
    if profile.years_experience is not None:
        overview["years_experience"] = profile.years_experience
    if profile.preferred_roles:
        overview["preferred_roles"] = profile.preferred_roles[:4]
    if profile.skills:
        overview["core_skills"] = profile.skills[:18]

    payload: dict = {"candidate_overview": overview}
    if selected:
        payload["selected_high_value_experiences"] = selected
    elif profile.experiences:
        payload["experiences_brief"] = [exp[:220] for exp in profile.experiences[:4]]
    elif profile.raw_text:
        payload["resume_excerpt"] = profile.raw_text.strip()[:1200]
    return json.dumps(payload, ensure_ascii=False, indent=2)
