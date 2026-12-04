"""投遞包 → Markdown（.md）：依 Notion Resume PDF Style Guide 資訊架構輸出乾淨 Markdown。"""
from __future__ import annotations

from typing import Any

_INTERVIEW_SECTIONS = [
    ("技術題", "technical_questions"),
    ("行為題", "behavioral_questions"),
    ("台灣特有題", "taiwan_specific_questions"),
    ("STAR 擬答", "sample_answers"),
    ("反向提問", "reverse_questions"),
    ("避雷提醒", "cautions"),
]


def _dict(val: Any) -> dict[str, Any]:
    return val if isinstance(val, dict) else {}


def _nonempty_list(val: Any) -> list[str]:
    if not isinstance(val, (list, tuple)):
        return []
    return [str(x).strip() for x in val if str(x).strip()]


def _has_structured_resume(resume: dict[str, Any]) -> bool:
    return bool(
        resume.get("header")
        or resume.get("summary_paragraphs")
        or resume.get("skill_groups")
        or resume.get("experience_sections")
        or resume.get("projects")
        or resume.get("education")
    )


def _render_resume_lines(resume: dict[str, Any], job_title: str, company: str) -> list[str]:
    lines: list[str] = []
    if not _has_structured_resume(resume):
        lines.append(f"# {job_title or '客製履歷'}")
        if company:
            lines.append(f"**{company}**")
        lines.append("")
        if resume.get("summary"):
            lines.extend(["## SUMMARY", "", str(resume["summary"]).strip(), ""])
        bullets = _nonempty_list(resume.get("bullets"))
        if bullets:
            lines.append("## HIGHLIGHTS")
            lines.append("")
            lines.extend(f"- {b}" for b in bullets)
            lines.append("")
        return lines

    header = _dict(resume.get("header"))
    name = str(header.get("name") or "").strip() or (job_title or "Resume")
    tagline = str(header.get("tagline") or "").strip()
    contact = str(header.get("contact") or "").strip()
    lines.append(f"# {name}")
    if tagline:
        lines.append(f"**{tagline}**")
    if contact:
        lines.append(contact)
    lines.append("")

    paragraphs = _nonempty_list(resume.get("summary_paragraphs"))
    if not paragraphs and resume.get("summary"):
        paragraphs = [str(resume["summary"]).strip()]
    if paragraphs:
        lines.extend(["---", "", "## SUMMARY", ""])
        for p in paragraphs:
            lines.extend([p, ""])

    skill_groups = [g for g in (resume.get("skill_groups") or []) if isinstance(g, dict)]
    if skill_groups:
        lines.extend(["---", "", "## CORE SKILLS", ""])
        for group in skill_groups:
            category = str(group.get("category") or "").strip()
            items = _nonempty_list(group.get("items"))
            if items:
                prefix = f"**{category}:** " if category else ""
                lines.append(f"- {prefix}{', '.join(items)}")
        lines.append("")

    experiences = [e for e in (resume.get("experience_sections") or []) if isinstance(e, dict)]
    if experiences:
        lines.extend(["---", "", "## PROFESSIONAL EXPERIENCE", ""])
        for exp in experiences:
            comp = str(exp.get("company") or "").strip()
            role = str(exp.get("role") or "").strip()
            title_parts = [p for p in (comp, role) if p]
            if title_parts:
                lines.append(f"### {' — '.join(title_parts)}")
            meta = " | ".join(
                p for p in (str(exp.get("period") or "").strip(), str(exp.get("location") or "").strip()) if p
            )
            if meta:
                lines.append(f"*{meta}*")
            lines.append("")
            exp_summary = str(exp.get("summary") or "").strip()
            if exp_summary:
                lines.extend([exp_summary, ""])
            for bullet in _nonempty_list(exp.get("bullets")):
                lines.append(f"- {bullet}")
            lines.append("")

    projects = [p for p in (resume.get("projects") or []) if isinstance(p, dict)]
    if projects:
        lines.extend(["---", "", "## SELECTED PROJECT", ""])
        for proj in projects:
            pname = str(proj.get("name") or "").strip()
            if pname:
                lines.extend([f"### {pname}", ""])
            for bullet in _nonempty_list(proj.get("bullets")):
                lines.append(f"- {bullet}")
            lines.append("")

    education = _nonempty_list(resume.get("education"))
    if education:
        lines.extend(["---", "", "## EDUCATION", ""])
        lines.extend(f"- {edu}" for edu in education)
        lines.append("")

    return lines


def build_markdown(pkg: dict[str, Any] | None) -> str:
    """將投遞包（履歷、求職信、面試準備）轉為乾淨的 Markdown 字串。"""
    data = pkg if isinstance(pkg, dict) else {}
    job_title = str(data.get("job_title") or "求職投遞包").strip()
    company = str(data.get("company") or "").strip()

    lines: list[str] = []
    resume = _dict(data.get("resume"))
    if resume:
        lines.extend(_render_resume_lines(resume, job_title, company))
    else:
        lines.append(f"# {job_title}")
        if company:
            lines.append(f"**{company}**")
        lines.append("")

    cover = _dict(data.get("cover_letter"))
    if cover:
        lines.extend(["---", "", "## COVER LETTER", ""])
        if cover.get("subject"):
            lines.extend([f"**主旨：** {str(cover['subject']).strip()}", ""])
        body = str(cover.get("body") or "").strip()
        if body:
            lines.extend([body, ""])

    interview = _dict(data.get("interview"))
    if interview:
        section_blocks: list[str] = []
        for label, key in _INTERVIEW_SECTIONS:
            items = _nonempty_list(interview.get(key))
            if items:
                section_blocks.append(f"### {label}")
                section_blocks.append("")
                section_blocks.extend(f"- {item}" for item in items)
                section_blocks.append("")
        if section_blocks:
            lines.extend(["---", "", "## INTERVIEW PREP", ""])
            lines.extend(section_blocks)

    return "\n".join(lines).rstrip() + "\n"
