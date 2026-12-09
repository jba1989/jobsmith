"""Cake / LinkedIn 履歷連結讀取：將公開個人檔案或履歷頁轉為純文字履歷。

安全與網路：沿用 jd_fetch 的 SSRF 防護（_guarded_read），逐跳驗證公開 IP、
限制回應大小與重新導向次數。LinkedIn 若回傳 authwall 或 HTTP 403/429/999，
會明確提示使用者改用 LinkedIn 內建「Save to PDF」匯出並上傳。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from app.intake.jd_fetch import _NEXT_DATA, JDFetchError, _guarded_read, _strip_html
from app.sources.base import clean

_MIN_LEN = 60
_MAX_TEXT = 24_000
_CAKE_NON_RESUME_PREFIXES = ("/jobs", "/companies", "/campaigns", "/search", "/sign_in", "/sign_up")
_LINKEDIN_AUTHWALL_MARKERS = (
    "authwall",
    "/uas/login",
    "session_key",
    "authwall-join-form",
)
_PRIVATE_PROFILE_MARKERS = (
    "sign in to view",
    "this profile is private",
    "login to view",
    "登入以查看",
    "此履歷未公開",
)


class ResumeFetchError(Exception):
    """履歷連結無法讀取或需要登入驗證。"""

    def __init__(self, message: str, *, rate_limited: bool = False, auth_required: bool = False):
        super().__init__(message)
        self.rate_limited = rate_limited
        self.auth_required = auth_required


@dataclass
class ResumeFetchResult:
    source: str
    url: str
    text: str
    candidate_name: str = ""
    headline: str = ""


def _is_cake_host(host: str) -> bool:
    return (
        host == "cake.me"
        or host.endswith(".cake.me")
        or host == "cakeresume.com"
        or host.endswith(".cakeresume.com")
    )


def _is_linkedin_host(host: str) -> bool:
    return host == "linkedin.com" or host.endswith(".linkedin.com")


def _read_html(url: str, *, site_label: str) -> str:
    try:
        content, enc = _guarded_read(url, None, "text/html,application/xhtml+xml")
    except JDFetchError as exc:
        if exc.rate_limited:
            raise ResumeFetchError(
                f"{site_label} 暫時限制自動讀取，請稍後再試，或改為匯出 PDF / Markdown 上傳。",
                rate_limited=True,
            ) from exc
        raise ResumeFetchError(str(exc)) from exc
    except Exception as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status in (403, 429, 999):
            raise ResumeFetchError(
                f"{site_label} 暫時限制自動讀取（HTTP {status}），建議改為匯出 PDF / Markdown 上傳。",
                rate_limited=True,
                auth_required=(site_label == "LinkedIn" and status == 999),
            ) from exc
        raise ResumeFetchError(f"無法連線讀取 {site_label} 履歷（{type(exc).__name__}）。") from exc
    return content.decode(enc, errors="replace")


def _str_val(val) -> str:
    if isinstance(val, str):
        return _strip_html(val)
    return ""


def _list_names(items) -> list[str]:
    if not isinstance(items, list):
        return []
    out: list[str] = []
    for item in items:
        if isinstance(item, str) and item.strip():
            out.append(clean(item))
        elif isinstance(item, dict):
            name = item.get("name") or item.get("label") or item.get("title") or ""
            if isinstance(name, str) and name.strip():
                out.append(clean(name))
    return out


def _format_period(item: dict) -> str:
    period = _str_val(item.get("period") or item.get("dateRange"))
    if period:
        return period
    start = _str_val(item.get("startDate") or item.get("start_date") or item.get("from"))
    end = _str_val(item.get("endDate") or item.get("end_date") or item.get("to"))
    if not end and item.get("isCurrent") or item.get("current"):
        end = "至今"
    if start and end:
        return f"{start} – {end}"
    return start or end


def _format_experiences(items) -> list[str]:
    if not isinstance(items, list):
        return []
    lines: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = _str_val(item.get("title") or item.get("role") or item.get("jobTitle") or item.get("position"))
        comp_raw = item.get("company") or item.get("organization") or item.get("organizationName") or item.get("companyName")
        company = _str_val(comp_raw.get("name") if isinstance(comp_raw, dict) else comp_raw)
        period = _format_period(item)
        desc = _str_val(item.get("description") or item.get("summary") or item.get("highlights"))
        header = " @ ".join(part for part in (title, company) if part)
        if period:
            header = f"{header} ({period})" if header else period
        if header or desc:
            lines.append(f"- {header}" if header else "-")
            if desc:
                lines.append(f"  {desc}")
    return lines


def _format_educations(items) -> list[str]:
    if not isinstance(items, list):
        return []
    lines: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        school_raw = item.get("school") or item.get("schoolName") or item.get("institution")
        school = _str_val(school_raw.get("name") if isinstance(school_raw, dict) else school_raw)
        degree = _str_val(item.get("degree") or item.get("degreeName"))
        major = _str_val(item.get("major") or item.get("fieldOfStudy") or item.get("department"))
        period = _format_period(item)
        parts = [p for p in (school, degree, major) if p]
        line = " / ".join(parts)
        if period:
            line = f"{line} ({period})" if line else period
        if line:
            lines.append(f"- {line}")
    return lines


def _format_resume_sections(
    *,
    name: str = "",
    headline: str = "",
    location: str = "",
    about: str = "",
    experiences: list[str] | None = None,
    educations: list[str] | None = None,
    skills: list[str] | None = None,
    projects: list[str] | None = None,
    extra_blocks: list[str] | None = None,
) -> str:
    sections: list[str] = []
    header_lines = [p for p in (name, headline, location) if p]
    if header_lines:
        sections.append("\n".join(header_lines))
    if about:
        sections.append(f"【關於我】\n{about}")
    if experiences:
        sections.append("【工作經歷】\n" + "\n".join(experiences))
    if educations:
        sections.append("【學歷】\n" + "\n".join(educations))
    if skills:
        sections.append("【技能】\n" + "、".join(dict.fromkeys(skills)))
    if projects:
        sections.append("【專案與作品】\n" + "\n".join(projects))
    if extra_blocks:
        sections.append("\n".join(extra_blocks))
    return "\n\n".join(s for s in sections if s.strip()).strip()


def _extract_json_ld_person(soup: BeautifulSoup) -> tuple[str, str, str]:
    """從 schema.org JSON-LD 抽取 Person 資訊，回傳 (name, headline, formatted_text)。"""
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text()
        if not raw or not raw.strip():
            continue
        try:
            payload = json.loads(raw)
        except Exception:
            continue
        candidates = payload if isinstance(payload, list) else [payload]
        person = None
        for node in candidates:
            if not isinstance(node, dict):
                continue
            graph = node.get("@graph")
            if isinstance(graph, list):
                candidates.extend(g for g in graph if isinstance(g, dict))
            node_type = node.get("@type")
            types = node_type if isinstance(node_type, list) else [node_type]
            if "Person" in types:
                person = node
                break
            if "ProfilePage" in types and isinstance(node.get("mainEntity"), dict):
                person = node["mainEntity"]
                break
        if not isinstance(person, dict):
            continue

        name = _str_val(person.get("name"))
        job_title = person.get("jobTitle")
        headline = ", ".join(clean(t) for t in job_title if isinstance(t, str) and t.strip()) if isinstance(job_title, list) else _str_val(job_title)
        about = _str_val(person.get("description"))
        address = person.get("address")
        location = ""
        if isinstance(address, dict):
            location = ", ".join(
                _str_val(address.get(k))
                for k in ("addressLocality", "addressRegion", "addressCountry")
                if _str_val(address.get(k))
            )

        experiences: list[str] = []
        works_for = person.get("worksFor")
        for org in (works_for if isinstance(works_for, list) else [works_for]):
            if isinstance(org, dict):
                org_name = _str_val(org.get("name"))
                role = _str_val(org.get("roleName") or headline)
                if org_name:
                    experiences.append(f"- {role} @ {org_name}" if role else f"- {org_name}")

        educations: list[str] = []
        alumni = person.get("alumniOf")
        for sch in (alumni if isinstance(alumni, list) else [alumni]):
            if isinstance(sch, dict):
                sch_name = _str_val(sch.get("name"))
                if sch_name:
                    educations.append(f"- {sch_name}")

        skills = _list_names(person.get("knowsAbout"))
        text = _format_resume_sections(
            name=name,
            headline=headline,
            location=location,
            about=about,
            experiences=experiences,
            educations=educations,
            skills=skills,
        )
        if text:
            return name, headline, text
    return "", "", ""


def _extract_dom_text(soup: BeautifulSoup) -> str:
    clone = BeautifulSoup(str(soup), "html.parser")
    for tag in clone(["script", "style", "noscript", "nav", "footer", "header", "form", "svg", "aside", "button"]):
        tag.decompose()
    main = clone.find("main") or clone.body or clone
    text = main.get_text("\n", strip=True)
    text = re.sub(r"\n{2,}", "\n", text)
    text = re.sub(r"\nPowered By\s*$", "", text, flags=re.IGNORECASE)
    return clean(text)


def _find_profile_dict(obj, depth: int = 0) -> dict | None:
    if depth > 4 or not isinstance(obj, dict):
        return None
    for key in ("profile", "resume", "user", "candidate"):
        val = obj.get(key)
        if isinstance(val, dict) and any(
            k in val for k in ("name", "displayName", "fullName", "experiences", "workExperiences", "snippets", "blocks")
        ):
            return val
    for val in obj.values():
        if isinstance(val, dict):
            found = _find_profile_dict(val, depth + 1)
            if found is not None:
                return found
    return None


def _extract_cake_next_data(html: str) -> tuple[str, str, str]:
    m = _NEXT_DATA.search(html)
    if not m:
        return "", "", ""
    try:
        data = json.loads(m.group(1))
    except Exception:
        return "", "", ""
    page_props = data.get("props", {}).get("pageProps", {})
    if not isinstance(page_props, dict):
        return "", "", ""

    profile = _find_profile_dict(page_props) or page_props
    name = _str_val(profile.get("name") or profile.get("displayName") or profile.get("fullName"))
    headline = _str_val(profile.get("headline") or profile.get("title") or profile.get("jobTitle") or profile.get("occupation"))
    location = _str_val(profile.get("location") or profile.get("city"))
    about = _str_val(profile.get("about") or profile.get("bio") or profile.get("summary") or profile.get("introduction") or profile.get("description"))

    experiences = _format_experiences(profile.get("experiences") or profile.get("workExperiences") or profile.get("careers"))
    educations = _format_educations(profile.get("educations") or profile.get("education"))
    skills = _list_names(profile.get("skills") or profile.get("tags") or profile.get("skillNames"))
    projects = _format_experiences(profile.get("projects") or profile.get("portfolios"))

    extra_blocks: list[str] = []
    for block in (profile.get("snippets") or profile.get("blocks") or []):
        if isinstance(block, dict):
            block_text = _str_val(block.get("html") or block.get("content") or block.get("text"))
            if block_text:
                extra_blocks.append(block_text)

    # 若只有被截斷的 SEO 摘要（結尾 "..."）且無任何結構化經歷/學歷/技能/區塊，放棄該殘缺片段以改用完整 DOM。
    if (
        about.endswith("...")
        and not any((experiences, educations, skills, projects, extra_blocks))
    ):
        return "", "", ""

    text = _format_resume_sections(
        name=name,
        headline=headline,
        location=location,
        about=about,
        experiences=experiences,
        educations=educations,
        skills=skills,
        projects=projects,
        extra_blocks=extra_blocks,
    )
    return name, headline, text


def _fetch_cake_resume(url: str) -> ResumeFetchResult:
    parsed = urlparse(url)
    path = (parsed.path or "").lower()
    if any(path.startswith(prefix) for prefix in _CAKE_NON_RESUME_PREFIXES):
        raise ResumeFetchError("這是 Cake 職缺或網站頁面網址，請貼上你的 Cake 個人履歷網址（例如 https://www.cake.me/me/你的帳號）。")

    html = _read_html(url, site_label="Cake")
    soup = BeautifulSoup(html, "html.parser")
    name, headline, next_text = _extract_cake_next_data(html)
    ld_name, ld_headline, ld_text = _extract_json_ld_person(soup)
    dom_text = _extract_dom_text(soup)

    lowered_dom = dom_text.lower()
    if any(marker in lowered_dom for marker in _PRIVATE_PROFILE_MARKERS) and len(next_text) < _MIN_LEN:
        raise ResumeFetchError(
            "無法讀取此 Cake 履歷（可能為不公開或需登入）。請將 Cake 履歷設為公開，或改為匯出 PDF / Markdown 上傳。",
            auth_required=True,
        )

    best_name = name or ld_name
    best_headline = headline or ld_headline
    # 選擇資訊最完整的抽取結果（例如 /resumes/<slug> 的完整履歷內容在 DOM，__NEXT_DATA__ 僅有截斷摘要時應採用較完整者）
    candidates = [t for t in (next_text, ld_text, dom_text) if len(t) >= _MIN_LEN]
    if not candidates:
        raise ResumeFetchError("無法從此 Cake 連結擷取足夠的履歷內容，請確認履歷已設為公開，或改為匯出 PDF / Markdown 上傳。")

    text = max(candidates, key=len)
    if not best_name and soup.title and soup.title.string:
        best_name = clean(soup.title.string).split("|")[0].split("-")[0].strip()[:60]
    return ResumeFetchResult(
        source="cake",
        url=url,
        text=text[:_MAX_TEXT],
        candidate_name=best_name,
        headline=best_headline,
    )


def _extract_linkedin_dom(soup: BeautifulSoup) -> tuple[str, str, str]:
    name_el = soup.select_one(".top-card-layout__title") or soup.find("h1")
    headline_el = soup.select_one(".top-card-layout__headline, .top-card-layout__second-subline")
    name = clean(name_el.get_text(" ", strip=True)) if name_el else ""
    headline = clean(headline_el.get_text(" ", strip=True)) if headline_el else ""

    about_el = soup.select_one("section.summary, [data-section='summary']")
    about = clean(about_el.get_text("\n", strip=True)) if about_el else ""

    experiences: list[str] = []
    for item in soup.select("section.experience li, [data-section='experience'] li, .experience-item"):
        item_text = clean(item.get_text(" · ", strip=True))
        if item_text:
            experiences.append(f"- {item_text}")

    educations: list[str] = []
    for item in soup.select("section.education li, [data-section='education'] li, .education__list-item"):
        item_text = clean(item.get_text(" · ", strip=True))
        if item_text:
            educations.append(f"- {item_text}")

    extra_blocks: list[str] = []
    for sel, label in (
        ("section.skills, [data-section='skills']", "【技能】"),
        ("section.certifications, [data-section='certifications']", "【證照】"),
        ("section.languages, [data-section='languages']", "【語言】"),
    ):
        el = soup.select_one(sel)
        if el:
            content = clean(el.get_text("\n", strip=True))
            if content:
                extra_blocks.append(f"{label}\n{content}")

    text = _format_resume_sections(
        name=name,
        headline=headline,
        about=about,
        experiences=experiences,
        educations=educations,
        extra_blocks=extra_blocks,
    )
    return name, headline, text


def _fetch_linkedin_resume(url: str) -> ResumeFetchResult:
    parsed = urlparse(url)
    path = (parsed.path or "").lower()
    if not (path.startswith("/in/") or path.startswith("/pub/")):
        raise ResumeFetchError("請提供 LinkedIn 個人檔案網址（例如 https://www.linkedin.com/in/你的帳號）。")

    html = _read_html(url, site_label="LinkedIn")
    lowered = html.lower()
    soup = BeautifulSoup(html, "html.parser")
    ld_name, ld_headline, ld_text = _extract_json_ld_person(soup)
    dom_name, dom_headline, dom_text = _extract_linkedin_dom(soup)

    best_text = dom_text if len(dom_text) >= len(ld_text) else ld_text
    if len(best_text) < _MIN_LEN or (
        any(marker in lowered for marker in _LINKEDIN_AUTHWALL_MARKERS) and len(dom_text) < _MIN_LEN
    ):
        raise ResumeFetchError(
            "LinkedIn 目前限制未登入讀取個人檔案（需登入驗證）。"
            "建議在 LinkedIn 個人檔案點選「更多 (More) → 存為 PDF (Save to PDF)」，再上傳該 PDF 履歷即可完整讀取過往經歷。",
            auth_required=True,
        )

    return ResumeFetchResult(
        source="linkedin",
        url=url,
        text=best_text[:_MAX_TEXT],
        candidate_name=dom_name or ld_name,
        headline=dom_headline or ld_headline,
    )


def fetch_resume_from_url(url: str) -> ResumeFetchResult:
    """從 Cake 或 LinkedIn 公開履歷連結抽取文字履歷。"""
    cleaned_url = (url or "").strip()
    parsed = urlparse(cleaned_url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or not host:
        raise ResumeFetchError("請輸入有效的履歷網址（需以 http:// 或 https:// 開頭）。")

    if _is_cake_host(host):
        return _fetch_cake_resume(cleaned_url)
    if _is_linkedin_host(host):
        return _fetch_linkedin_resume(cleaned_url)
    raise ResumeFetchError(
        "目前僅支援 Cake（cake.me）與 LinkedIn（linkedin.com/in/...）履歷連結；"
        "其他格式請直接上傳 PDF、DOCX 或 Markdown 履歷。"
    )
