"""貼 JD 網址自動抓取：104 走官方 job content API（品質最佳），其他站走通用 HTML 抽取。

104 職缺頁是 JS 渲染，直接抓 HTML 無內容，故偵測 job id 改打官方 content API；
通用網址用 BeautifulSoup 取主文（移除 script/nav/footer 等雜訊）。失敗一律拋 JDFetchError，
由端點轉成友善訊息，請使用者改貼 JD 文字。

安全：URL 由使用者提供 → server 端抓取屬 SSRF 面向。抓取前解析主機全部 IP，只允許
全球公開位址，並把實際連線鎖定至已驗證 IP（保留原 Host/TLS SNI）；redirect 逐跳重新
驗證；回應設大小上限避免被超大內容打爆記憶體。
"""
from __future__ import annotations

import ipaddress
import json
import re
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.sources.base import UA, clean, http_get

_104_JOB = re.compile(r"104\.com\.tw/job/(\w+)")
_104_COMPANY = re.compile(r"104\.com\.tw/company/(\w+)")
_104_CONTENT = "https://www.104.com.tw/job/ajax/content/{jid}"
_104_COMP_CONTENT = "https://www.104.com.tw/company/ajax/content/{cid}"
_CAKE_JOB = re.compile(r"cake\.me/(?:companies/[^/]+/)?jobs/")
_YOURATOR_JOB = re.compile(r"yourator\.co/(?:companies/[^/]+/)?jobs/")
_NEXT_DATA = re.compile(r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>', re.S)
_MIN_LEN = 60
_MAX_TEXT = 8000        # 控制送進 LLM 的長度
_MAX_BYTES = 5_000_000  # 單次抓取回應大小上限（防 OOM）
_MAX_REDIRECTS = 4


class JDFetchError(Exception):
    """抓取失敗或內容過短，請使用者改貼 JD 文字。"""

    def __init__(self, message: str, *, rate_limited: bool = False):
        super().__init__(message)
        self.rate_limited = rate_limited


@dataclass
class JDFetchResult:
    title: str
    company: str
    text: str
    source: str
    company_info: dict | None = None


def _guard_host(url: str) -> tuple[str, ...]:
    """解析並回傳主機的全球公開 IP；任一非公開位址即拒絕（防 SSRF）。"""
    parsed = urlparse(url)
    host = parsed.hostname
    if parsed.scheme not in ("http", "https") or not host:
        raise JDFetchError("無效的網址。")
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except Exception as exc:
        raise JDFetchError("無法解析網址主機。") from exc

    addresses: list[str] = []
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError as exc:
            raise JDFetchError("無法解析網址主機。") from exc
        if not ip.is_global:
            raise JDFetchError("基於安全考量，不允許抓取內部或保留位址。")
        normalized = str(ip)
        if normalized not in addresses:
            addresses.append(normalized)
    if not addresses:
        raise JDFetchError("無法解析網址主機。")
    return tuple(addresses)


def _guarded_read(url: str, referer: str | None, accept: str) -> tuple[bytes, str]:
    """逐跳驗證並鎖定已驗證 IP；串流讀取設大小上限，回 (content, encoding)。"""
    headers = {"User-Agent": UA, "Accept": accept}
    if referer:
        headers["Referer"] = referer
    cur, hops = url, 0
    while True:
        addresses = _guard_host(cur)
        original = httpx.URL(cur)
        host_header = original.netloc.decode("ascii")
        sni_hostname = original.raw_host.decode("ascii")
        redirect_url: str | None = None
        last_connect_error: Exception | None = None

        # 每一跳使用獨立 client，避免不同原始 host 共用同一個「IP origin」TLS 連線。
        with httpx.Client(trust_env=False, follow_redirects=False) as client:
            for address in addresses:
                pinned_url = original.copy_with(host=address)
                request_headers = {**headers, "Host": host_header}
                try:
                    with client.stream(
                        "GET",
                        pinned_url,
                        headers=request_headers,
                        timeout=20,
                        follow_redirects=False,
                        extensions={"sni_hostname": sni_hostname},
                    ) as r:
                        if (r.is_redirect and r.headers.get("location")
                                and hops < _MAX_REDIRECTS):
                            redirect_url = urljoin(cur, r.headers["location"])
                            break
                        if getattr(r, "status_code", 200) in (403, 429):
                            raise JDFetchError(
                                f"來源網站暫時限制讀取（HTTP {r.status_code}），請稍後再試或點「看原職缺」。",
                                rate_limited=True,
                            )
                        r.raise_for_status()
                        total, chunks = 0, []
                        for chunk in r.iter_bytes():
                            total += len(chunk)
                            if total > _MAX_BYTES:
                                raise JDFetchError("回應內容過大，已中止抓取。")
                            chunks.append(chunk)
                        return b"".join(chunks), (r.encoding or "utf-8")
                except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                    last_connect_error = exc

        if redirect_url is not None:
            cur = redirect_url
            hops += 1
            continue
        if last_connect_error is not None:
            raise last_connect_error
        raise JDFetchError("無法連線至網址主機。")


def _http_json(url: str, referer: str) -> dict:
    content, _ = _guarded_read(url, referer, "application/json")
    return json.loads(content)


def _http_html(url: str) -> str:
    content, enc = _guarded_read(url, None, "text/html,application/xhtml+xml")
    return content.decode(enc, errors="replace")


def _s(x) -> str:
    """只取字串值（避免把 dict/list 直接塞進 JD 變亂碼）。"""
    return clean(x) if isinstance(x, str) else ""


def _descs(items) -> str:
    """list[{description}] → 頓號串接（職務類別/擅長工具/工作技能）。"""
    if not isinstance(items, list):
        return ""
    return "、".join(clean(i.get("description", "")) for i in items
                    if isinstance(i, dict) and i.get("description"))


def _langs(items) -> str:
    if not isinstance(items, list):
        return ""
    return "、".join(clean(i.get("language", "")) for i in items
                    if isinstance(i, dict) and i.get("language"))


def _addr(detail: dict) -> str:
    return clean("".join(_s(detail.get(k)) for k in ("addressRegion", "addressArea", "addressDetail")))


def _format_104(detail: dict, cond: dict) -> str:
    """組出完整 JD：工作內容 + 工作條件 + 條件要求（盡量貼近 104 頁面分區）。"""
    majors = "、".join(str(m) for m in cond.get("major")) if isinstance(cond.get("major"), list) else _s(cond.get("major"))
    rows = [
        ("【工作內容】", _s(detail.get("jobDescription"))),
        ("職務類別：", _descs(detail.get("jobCategory"))),
        ("工作待遇：", _s(detail.get("salary"))),
        ("工作性質：", _s(detail.get("jobType")) or _descs(detail.get("workType"))),
        ("上班地點：", _addr(detail)),
        ("管理責任：", _s(detail.get("manageResp"))),
        ("出差外派：", _s(detail.get("businessTrip"))),
        ("上班時段：", _s(detail.get("workPeriod"))),
        ("休假制度：", _s(detail.get("vacationPolicy"))),
        ("可上班日：", _s(detail.get("startWorkingDay"))),
        ("需求人數：", _s(detail.get("needEmp"))),
        ("\n【條件要求】", ""),
        ("工作經歷：", _s(cond.get("workExp"))),
        ("學歷要求：", _s(cond.get("edu"))),
        ("科系要求：", majors),
        ("語文條件：", _langs(cond.get("language"))),
        ("擅長工具：", _descs(cond.get("specialty"))),
        ("工作技能：", _descs(cond.get("skill"))),
        ("其他條件：", _s(cond.get("other"))),
    ]
    lines = []
    for label, val in rows:
        if label.startswith(("【", "\n【")):
            lines.append(f"{label}\n{val}".rstrip())
        elif val:
            lines.append(f"{label}{val}")
    return "\n".join(line for line in lines if line.strip())


def _compact_company_info(raw: dict) -> dict | None:
    """只保留非空欄位，避免回傳空殼。"""
    cleaned = {k: v for k, v in raw.items() if isinstance(v, str) and v.strip()}
    return cleaned or None


def _fetch_104_company(cust_url: str, industry: str) -> dict | None:
    """從 104 公司頁 API 補齊公司簡介／主要商品服務（失敗不影響主 JD）。"""
    info: dict[str, str] = {}
    if industry:
        info["industry"] = industry
    if cust_url:
        info["company_url"] = cust_url
    m = _104_COMPANY.search(cust_url or "")
    if not m:
        return _compact_company_info(info)
    cid = m.group(1)
    try:
        r = http_get(_104_COMP_CONTENT.format(cid=cid), referer=cust_url)
        if getattr(r, "ok", False):
            comp = (r.json().get("data") or {})
            indcat = _s(comp.get("indcat"))
            if indcat:
                info["industry"] = indcat
            profile = _s(comp.get("profile"))
            if profile:
                info["description"] = profile[:1200]
            product = _s(comp.get("product"))
            if product:
                info["product"] = product[:800]
            emp_no = _s(comp.get("empNo"))
            if emp_no:
                info["employees"] = emp_no
    except Exception:
        pass
    return _compact_company_info(info)


def _fetch_104(jid: str, *, include_company: bool = True) -> JDFetchResult:
    # 104 content 走 requests（與搜尋同一管道，httpx 會被回 403）；host 由我們寫死、jid 為 \w+，無 SSRF 風險。
    r = http_get(_104_CONTENT.format(jid=jid), referer=f"https://www.104.com.tw/job/{jid}")
    if not getattr(r, "ok", False):
        code = getattr(r, "status_code", "?")
        raise JDFetchError(
            f"104 內容讀取失敗（HTTP {code}），請改貼 JD 文字。",
            rate_limited=(code in (403, 429)),
        )
    data = r.json().get("data") or {}
    header = data.get("header") or {}
    detail = data.get("jobDetail") or {}
    cond = data.get("condition") or {}
    title = clean(header.get("jobName") or "")
    company = clean(header.get("custName") or "")
    text = clean(_format_104(detail, cond))
    if len(text) < _MIN_LEN:
        raise JDFetchError("104 職缺內容過短或無法解析，請改貼 JD 文字。")
    company_info = None
    if include_company:
        cust_url = _s(header.get("custUrl"))
        industry = _s(data.get("industry"))
        company_info = _fetch_104_company(cust_url, industry)
    return JDFetchResult(
        title=title,
        company=company,
        text=text[:_MAX_TEXT],
        source="104",
        company_info=company_info,
    )


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    if "<" not in raw:
        return clean(raw)
    soup = BeautifulSoup(raw, "html.parser")
    return clean(re.sub(r"\n{2,}", "\n", soup.get_text("\n", strip=True)))


def _fetch_cake(url: str) -> JDFetchResult:
    """Cake 職缺頁優先從 __NEXT_DATA__ 取結構化 JD 與公司簡介，失敗退回通用 HTML 抽取。"""
    html = _http_html(url)
    m = _NEXT_DATA.search(html)
    if m:
        try:
            data = json.loads(m.group(1))
            page_props = data.get("props", {}).get("pageProps", {})
            job_obj = page_props.get("job") or {}
            page_obj = page_props.get("page") or job_obj.get("page") or {}
            if not isinstance(job_obj, dict):
                job_obj = {}
            if not isinstance(page_obj, dict):
                page_obj = {}
            title = clean(job_obj.get("title") or "")
            company = clean(page_obj.get("name") or "")
            desc = _strip_html(job_obj.get("description") or "")
            reqs = _strip_html(job_obj.get("requirements") or "")
            parts = []
            if desc:
                parts.append(f"【工作內容】\n{desc}")
            if reqs:
                parts.append(f"【條件要求】\n{reqs}")
            text = "\n\n".join(parts).strip()
            if len(text) >= _MIN_LEN:
                inds = page_obj.get("industries") or []
                ind_text = "、".join(
                    clean(i.get("name") if isinstance(i, dict) else str(i))
                    for i in inds if i
                ) if isinstance(inds, list) else ""
                comp_desc = _strip_html(page_obj.get("description") or page_obj.get("about") or "")
                company_info = _compact_company_info({
                    "industry": ind_text,
                    "description": comp_desc[:1200],
                    "company_url": _s(page_obj.get("websiteUrl")),
                })
                return JDFetchResult(
                    title=title,
                    company=company,
                    text=text[:_MAX_TEXT],
                    source="cake",
                    company_info=company_info,
                )
        except Exception:
            pass
    return _fetch_generic_from_html(html)


def _fetch_yourator(url: str) -> JDFetchResult:
    """Yourator 職缺頁專用 DOM 清理，移除導覽列、按鈕與推薦職缺雜訊。"""
    html = _http_html(url)
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    title = clean(h1.get_text(" ", strip=True) if h1 else (soup.title.string if soup.title and soup.title.string else ""))
    comp_el = soup.select_one(".company-name, a[href*='/companies/']:not([href*='/jobs/'])")
    company = clean(comp_el.get_text(" ", strip=True) if comp_el else "")

    for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "form", "svg", "aside", "button"]):
        tag.decompose()
    for sel in ("[role='navigation']", "[class*='navbar']", "[class*='footer']", "[class*='recommend']", "[class*='related']"):
        for tag in soup.select(sel):
            tag.decompose()

    main = soup.find("main") or soup.select_one(".job-content, .job__content, article") or soup.body or soup
    text = main.get_text("\n", strip=True)
    text = clean(re.sub(r"\n{2,}", "\n", text))
    if len(text) < _MIN_LEN:
        raise JDFetchError("無法從該網址擷取足夠內容，請改貼 JD 文字。")

    meta_desc = soup.find("meta", attrs={"name": "description"}) or soup.find("meta", attrs={"property": "og:description"})
    desc_content = clean(meta_desc.get("content", "")) if meta_desc else ""
    company_info = _compact_company_info({"description": desc_content[:600]}) if desc_content else None

    return JDFetchResult(
        title=title[:120],
        company=company[:120],
        text=text[:_MAX_TEXT],
        source="yourator",
        company_info=company_info,
    )


def _fetch_generic_from_html(html: str) -> JDFetchResult:
    soup = BeautifulSoup(html, "html.parser")
    title = clean(soup.title.string if soup.title and soup.title.string else "")
    for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "form", "svg", "aside", "button"]):
        tag.decompose()
    main = soup.find("main") or soup.body or soup
    text = main.get_text("\n", strip=True)
    text = clean(re.sub(r"\n{2,}", "\n", text))
    if len(text) < _MIN_LEN:
        raise JDFetchError("無法從該網址擷取足夠內容，請改貼 JD 文字。")
    return JDFetchResult(title=title[:120], company="", text=text[:_MAX_TEXT], source="web")


def _fetch_generic(url: str) -> JDFetchResult:
    return _fetch_generic_from_html(_http_html(url))


def fetch_jd(url: str, *, include_company: bool = True) -> JDFetchResult:
    """從職缺網址抽取 JD：104 走官方 API，Cake 解 __NEXT_DATA__，Yourator 走專用 DOM 清理，其餘走通用 HTML。"""
    url = (url or "").strip()
    if not url.startswith(("http://", "https://")):
        raise JDFetchError("請輸入有效的網址（需以 http:// 或 https:// 開頭）。")
    m = _104_JOB.search(url)
    try:
        if m:
            return _fetch_104(m.group(1), include_company=include_company)
        if _CAKE_JOB.search(url):
            return _fetch_cake(url)
        if _YOURATOR_JOB.search(url):
            return _fetch_yourator(url)
        return _fetch_generic(url)
    except JDFetchError:
        raise
    except Exception as exc:  # 網路/解析錯誤 → 統一轉友善錯誤
        raise JDFetchError(f"抓取失敗（{type(exc).__name__}），請改貼 JD 文字。") from exc
