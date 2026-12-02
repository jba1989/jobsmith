"""客製履歷 → PDF（.pdf）：嚴格依 Notion Resume PDF Style Guide 產出 A4 直向履歷。"""
from __future__ import annotations

import os
import re
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]+")
_FONT_CACHE: tuple[str, str] | None = None

_CJK_FONT_PAIRS: list[tuple[tuple[str, int | None], tuple[str, int | None]]] = [
    (("/System/Library/Fonts/STHeiti Light.ttc", 0), ("/System/Library/Fonts/STHeiti Medium.ttc", 0)),
    (("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", None), ("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", None)),
    ((r"C:\Windows\Fonts\msjh.ttc", 0), (r"C:\Windows\Fonts\msjhbd.ttc", 0)),
    ((r"C:\Windows\Fonts\msyh.ttc", 0), (r"C:\Windows\Fonts\msyhbd.ttc", 0)),
    (("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0), ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 0)),
]


def _load_ttfont(name: str, path: str, subfont_index: int | None) -> bool:
    if not os.path.exists(path):
        return False
    try:
        font = TTFont(name, path, subfontIndex=subfont_index) if subfont_index is not None else TTFont(name, path)
        pdfmetrics.registerFont(font)
        return True
    except Exception:
        return False


def _resolve_cjk_fonts() -> tuple[str, str]:
    """註冊並回傳支援繁中/英文的 (regular_font, bold_font)。"""
    global _FONT_CACHE
    if _FONT_CACHE is not None:
        return _FONT_CACHE

    for (reg_path, reg_idx), (bold_path, bold_idx) in _CJK_FONT_PAIRS:
        if _load_ttfont("JobsmithCJK", reg_path, reg_idx):
            bold_name = "JobsmithCJKBold" if _load_ttfont("JobsmithCJKBold", bold_path, bold_idx) else "JobsmithCJK"
            _FONT_CACHE = ("JobsmithCJK", bold_name)
            return _FONT_CACHE

    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    _FONT_CACHE = ("STSong-Light", "STSong-Light")
    return _FONT_CACHE


def _markup(text: str, *, bold: bool = False, use_cjk: bool = False) -> str:
    """混合排版：英文與數字固定走 Helvetica / Helvetica-Bold，中文走 CJK 字型。"""
    if not use_cjk:
        return escape(text)
    latin_font = "Helvetica-Bold" if bold else "Helvetica"
    parts: list[str] = []
    pos = 0
    for m in _CJK_RE.finditer(text):
        if m.start() > pos:
            parts.append(f'<font name="{latin_font}">{escape(text[pos:m.start()])}</font>')
        parts.append(escape(m.group(0)))
        pos = m.end()
    if pos < len(text):
        parts.append(f'<font name="{latin_font}">{escape(text[pos:])}</font>')
    return "".join(parts)


def _contains_cjk(obj: Any) -> bool:
    if isinstance(obj, str):
        return bool(_CJK_RE.search(obj))
    if isinstance(obj, dict):
        return any(_contains_cjk(v) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return any(_contains_cjk(v) for v in obj)
    return False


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


def _make_styles(regular: str, bold: str) -> dict[str, ParagraphStyle]:
    dark = HexColor("#111827")
    body = HexColor("#1F2937")
    muted = HexColor("#4B5563")
    return {
        "name": ParagraphStyle(
            "ResumeName", fontName=bold, fontSize=24, leading=27,
            alignment=TA_CENTER, textColor=dark, spaceAfter=3,
        ),
        "tagline": ParagraphStyle(
            "ResumeTagline", fontName=bold, fontSize=12.5, leading=16,
            alignment=TA_CENTER, textColor=body, spaceAfter=3,
        ),
        "contact": ParagraphStyle(
            "ResumeContact", fontName=regular, fontSize=12, leading=14,
            alignment=TA_CENTER, textColor=muted, spaceAfter=6,
        ),
        "section": ParagraphStyle(
            "ResumeSection", fontName=bold, fontSize=14, leading=17,
            alignment=TA_LEFT, textColor=dark, spaceAfter=4, keepWithNext=True,
        ),
        "role": ParagraphStyle(
            "ResumeRole", fontName=bold, fontSize=13, leading=16,
            alignment=TA_LEFT, textColor=dark, spaceBefore=5, spaceAfter=1.5, keepWithNext=True,
        ),
        "meta": ParagraphStyle(
            "ResumeMeta", fontName=regular, fontSize=11.5, leading=14.5,
            alignment=TA_LEFT, textColor=muted, spaceAfter=3, keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "ResumeBody", fontName=regular, fontSize=12, leading=15.1,
            alignment=TA_LEFT, textColor=body, spaceAfter=4,
        ),
        "bullet": ParagraphStyle(
            "ResumeBullet", fontName=regular, fontSize=12, leading=15.1,
            alignment=TA_LEFT, textColor=body,
            leftIndent=14, firstLineIndent=0, bulletIndent=3, spaceAfter=3.5,
        ),
    }


def _add_section_header(story: list, title: str, styles: dict[str, ParagraphStyle], use_cjk: bool) -> None:
    story.append(Spacer(1, 4))
    story.append(HRFlowable(width="100%", thickness=0.75, color=HexColor("#374151"), spaceAfter=4))
    story.append(Paragraph(_markup(title.upper(), bold=True, use_cjk=use_cjk), styles["section"]))


def _add_bullets(story: list, items: list[str], styles: dict[str, ParagraphStyle], use_cjk: bool) -> None:
    for item in items:
        story.append(Paragraph(f"<bullet>&bull;</bullet>{_markup(item, use_cjk=use_cjk)}", styles["bullet"]))


def build_resume_pdf(pkg: dict[str, Any] | None) -> bytes:
    """只輸出履歷本體為 A4 Portrait PDF（15mm 左右、11mm 上下邊界，正文 12pt）。"""
    data = pkg if isinstance(pkg, dict) else {}
    resume = _dict(data.get("resume"))
    if not resume and any(
        k in data for k in ("summary", "bullets", "header", "experience_sections", "skill_groups")
    ):
        resume = data

    job_title = str(data.get("job_title") or "Resume").strip()
    company = str(data.get("company") or "").strip()

    use_cjk = _contains_cjk({"job_title": job_title, "company": company, "resume": resume})
    regular, bold = _resolve_cjk_fonts() if use_cjk else ("Helvetica", "Helvetica-Bold")
    styles = _make_styles(regular, bold)

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=11 * mm,
        bottomMargin=11 * mm,
        title=job_title or "Resume",
    )

    story: list = []
    if not _has_structured_resume(resume):
        story.append(Paragraph(_markup(job_title or "Resume", bold=True, use_cjk=use_cjk), styles["name"]))
        if company:
            story.append(Paragraph(_markup(company, bold=True, use_cjk=use_cjk), styles["tagline"]))
        if resume.get("summary"):
            _add_section_header(story, "SUMMARY", styles, use_cjk)
            story.append(Paragraph(_markup(str(resume["summary"]).strip(), use_cjk=use_cjk), styles["body"]))
        bullets = _nonempty_list(resume.get("bullets"))
        if bullets:
            _add_section_header(story, "HIGHLIGHTS", styles, use_cjk)
            _add_bullets(story, bullets, styles, use_cjk)
        doc.build(story)
        return buf.getvalue()

    header = _dict(resume.get("header"))
    name = str(header.get("name") or "").strip() or job_title
    tagline = str(header.get("tagline") or "").strip()
    contact = str(header.get("contact") or "").strip()
    story.append(Paragraph(_markup(name, bold=True, use_cjk=use_cjk), styles["name"]))
    if tagline:
        story.append(Paragraph(_markup(tagline, bold=True, use_cjk=use_cjk), styles["tagline"]))
    if contact:
        story.append(Paragraph(_markup(contact, use_cjk=use_cjk), styles["contact"]))

    paragraphs = _nonempty_list(resume.get("summary_paragraphs"))
    if not paragraphs and resume.get("summary"):
        paragraphs = [str(resume["summary"]).strip()]
    if paragraphs:
        _add_section_header(story, "SUMMARY", styles, use_cjk)
        for p in paragraphs:
            story.append(Paragraph(_markup(p, use_cjk=use_cjk), styles["body"]))

    skill_groups = [g for g in (resume.get("skill_groups") or []) if isinstance(g, dict)]
    if skill_groups:
        _add_section_header(story, "CORE SKILLS", styles, use_cjk)
        for group in skill_groups:
            category = str(group.get("category") or "").strip()
            items = _nonempty_list(group.get("items"))
            if not items:
                continue
            prefix = f"<b>{_markup(category + ':', bold=True, use_cjk=use_cjk)}</b> " if category else ""
            story.append(
                Paragraph(
                    f"<bullet>&bull;</bullet>{prefix}{_markup(', '.join(items), use_cjk=use_cjk)}",
                    styles["bullet"],
                )
            )

    experiences = [e for e in (resume.get("experience_sections") or []) if isinstance(e, dict)]
    if experiences:
        _add_section_header(story, "PROFESSIONAL EXPERIENCE", styles, use_cjk)
        for exp in experiences:
            comp = str(exp.get("company") or "").strip()
            role = str(exp.get("role") or "").strip()
            title = " — ".join(p for p in (comp, role) if p)
            if title:
                story.append(Paragraph(_markup(title, bold=True, use_cjk=use_cjk), styles["role"]))
            meta = " | ".join(
                p for p in (str(exp.get("period") or "").strip(), str(exp.get("location") or "").strip()) if p
            )
            if meta:
                story.append(Paragraph(_markup(meta, use_cjk=use_cjk), styles["meta"]))
            exp_summary = str(exp.get("summary") or "").strip()
            if exp_summary:
                story.append(Paragraph(_markup(exp_summary, use_cjk=use_cjk), styles["body"]))
            _add_bullets(story, _nonempty_list(exp.get("bullets")), styles, use_cjk)

    projects = [p for p in (resume.get("projects") or []) if isinstance(p, dict)]
    if projects:
        _add_section_header(story, "SELECTED PROJECT", styles, use_cjk)
        for proj in projects:
            pname = str(proj.get("name") or "").strip()
            if pname:
                story.append(Paragraph(_markup(pname, bold=True, use_cjk=use_cjk), styles["role"]))
            _add_bullets(story, _nonempty_list(proj.get("bullets")), styles, use_cjk)

    education = _nonempty_list(resume.get("education"))
    if education:
        _add_section_header(story, "EDUCATION", styles, use_cjk)
        _add_bullets(story, education, styles, use_cjk)

    doc.build(story)
    return buf.getvalue()
