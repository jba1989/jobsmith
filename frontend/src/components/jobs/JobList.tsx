import { useState } from "react"
import type { CompanyBrief, JobDetailData, JobMatch, StructuredJD } from "../../types"
import { SRC_LABEL } from "../../lib/sources"
import {
  fetchCompanyResearch,
  fetchJobDetail,
  getCachedCompanyBrief,
  getCachedJobDetail,
} from "../../lib/jobDetails"
import { Card } from "../../ui/Card"
import { Button } from "../../ui/Button"
import { Badge } from "../../ui/Badge"
import {
  AlertTriangle,
  Building2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  ExternalLink,
  Loader2,
  Search,
  Sparkles,
} from "../../ui/icons"
import { jobExperienceLabel } from "./experience"
import { getPaginationItems } from "./pagination"
import { jobWorkModeBadge } from "../../lib/workMode"

const PAGE_SIZE = 8

// 適配以高/中/低色帶呈現（內部仍用 fit_score 排序/篩選）；避免與投遞包的「匹配評分」數字打架。
function fitBand(s: number) {
  return s >= 80 ? { label: "高", cls: "from-emerald-500 to-emerald-600" }
    : s >= 60 ? { label: "中", cls: "from-amber-500 to-amber-600" }
      : { label: "低", cls: "from-slate-400 to-slate-500" }
}

function FitBadge({ score }: { score: number }) {
  const b = fitBand(score)
  return (
    <div className={`shrink-0 w-14 h-14 rounded-xl bg-gradient-to-br ${b.cls} text-white grid place-items-center text-center`}>
      <div className="text-xl font-bold leading-none">{b.label}</div>
      <div className="text-[9px] opacity-85 mt-0.5">適配</div>
    </div>
  )
}

function evidenceLabel(level?: JobMatch["evidence_level"]) {
  if (level === "high") return "資料完整度高"
  if (level === "medium") return "資料完整度中"
  if (level === "low") return "資料完整度低"
  return ""
}

function CompanyBriefPanel({ brief }: { brief: CompanyBrief }) {
  return (
    <div className="mt-2.5 rounded-lg border border-brand-100 bg-brand-50/40 p-3 text-xs text-slate-700 space-y-1.5">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="font-semibold text-brand-800">AI 公司情報</span>
        {brief.industry && <Badge tone="brand">{brief.industry}</Badge>}
        {brief.size && <Badge tone="slate">{brief.size}</Badge>}
        {brief.funding && <Badge tone="slate">{brief.funding}</Badge>}
      </div>
      {brief.salary_range && <p><span className="font-medium text-slate-800">薪資概況：</span>{brief.salary_range}</p>}
      {brief.culture_summary && <p><span className="font-medium text-slate-800">文化與評價：</span>{brief.culture_summary}</p>}
      {brief.benefits.length > 0 && (
        <p><span className="font-medium text-slate-800">福利亮點：</span>{brief.benefits.slice(0, 6).join("、")}</p>
      )}
      {brief.red_flags.length > 0 && (
        <p className="text-amber-800"><span className="font-medium">留意事項：</span>{brief.red_flags.slice(0, 3).join("；")}</p>
      )}
      {brief.note && <p className="text-slate-500">{brief.note}</p>}
    </div>
  )
}

function hasStructuredContent(s?: StructuredJD | null): s is StructuredJD {
  if (!s) return false
  return Boolean(
    s.salary
    || s.benefits.length > 0
    || s.work_description.length > 0
    || s.requirements.length > 0
    || s.nice_to_have.length > 0,
  )
}

function StructuredJDSections({ s, rawText }: { s: StructuredJD; rawText: string }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-3.5 space-y-3 text-sm text-slate-700">
      <div className="space-y-1">
        <h4 className="text-xs font-semibold text-slate-900">1. 薪資</h4>
        <p className="text-sm text-slate-800">{s.salary || "（原文未明確標示）"}</p>
      </div>

      <div className="space-y-1">
        <h4 className="text-xs font-semibold text-slate-900">2. 福利</h4>
        {s.benefits.length > 0 ? (
          <ul className="list-disc pl-5 space-y-0.5 text-xs leading-relaxed">
            {s.benefits.map((b, idx) => <li key={idx}>{b}</li>)}
          </ul>
        ) : (
          <p className="text-xs text-slate-500">（原文未列舉詳細福利）</p>
        )}
      </div>

      <div className="space-y-1">
        <h4 className="text-xs font-semibold text-slate-900">3. 工作描述</h4>
        {s.work_description.length > 0 ? (
          <ul className="list-disc pl-5 space-y-0.5 text-xs leading-relaxed">
            {s.work_description.map((w, idx) => <li key={idx}>{w}</li>)}
          </ul>
        ) : (
          <p className="text-xs text-slate-500">（未抽取出條列工作內容，可展開下方原文查看）</p>
        )}
      </div>

      {(s.requirements.length > 0 || s.nice_to_have.length > 0 || s.work_mode_note) && (
        <div className="pt-2 border-t border-slate-100 space-y-2 text-xs">
          {s.work_mode_note && (
            <p><span className="font-semibold text-slate-800">遠端／工作型態：</span>{s.work_mode_note}</p>
          )}
          {s.requirements.length > 0 && (
            <div className="space-y-1">
              <h5 className="font-semibold text-slate-800">條件要求</h5>
              <ul className="list-disc pl-5 space-y-0.5 leading-relaxed">
                {s.requirements.map((r, idx) => <li key={idx}>{r}</li>)}
              </ul>
            </div>
          )}
          {s.nice_to_have.length > 0 && (
            <div className="space-y-1">
              <h5 className="font-semibold text-slate-800">加分條件</h5>
              <ul className="list-disc pl-5 space-y-0.5 leading-relaxed">
                {s.nice_to_have.map((n, idx) => <li key={idx}>{n}</li>)}
              </ul>
            </div>
          )}
        </div>
      )}

      {rawText && (
        <details className="pt-1 text-xs text-slate-500">
          <summary className="cursor-pointer hover:text-slate-700 select-none">查看淨化後原文</summary>
          <div className="mt-2 rounded border border-slate-100 bg-slate-50 p-2.5 whitespace-pre-wrap leading-relaxed max-h-60 overflow-y-auto text-slate-600">
            {rawText}
          </div>
        </details>
      )}
    </div>
  )
}

function JobCard(
  { m, onPick, pending, allowPackageGeneration }:
  {
    m: JobMatch
    onPick: (m: JobMatch) => void
    pending?: boolean
    allowPackageGeneration: boolean
  },
) {
  const [expanded, setExpanded] = useState(false)
  const [detail, setDetail] = useState<JobDetailData | null>(() => getCachedJobDetail(m.job.url) || null)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [detailError, setDetailError] = useState("")
  const [brief, setBrief] = useState<CompanyBrief | null>(() => getCachedCompanyBrief(m.job.company) || null)
  const [loadingBrief, setLoadingBrief] = useState(false)
  const [briefError, setBriefError] = useState("")

  const exp = jobExperienceLabel(m.job)
  const workMode = jobWorkModeBadge(m.job)
  const evidence = evidenceLabel(m.evidence_level)

  async function toggleExpand() {
    const next = !expanded
    setExpanded(next)
    if (!next || detail || loadingDetail) return
    if (!m.job.url) {
      setDetailError("此職缺未提供原始網址，以下顯示搜尋摘要。")
      return
    }
    setLoadingDetail(true)
    setDetailError("")
    try {
      const res = await fetchJobDetail(m.job)
      setDetail(res)
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : "無法讀取職缺詳細內容，請點「看原職缺」查看。")
    } finally {
      setLoadingDetail(false)
    }
  }

  async function handleResearchCompany(e: React.MouseEvent) {
    e.stopPropagation()
    if (!m.job.company || loadingBrief || brief) return
    setLoadingBrief(true)
    setBriefError("")
    try {
      const res = await fetchCompanyResearch(m.job.company)
      setBrief(res)
    } catch (err) {
      setBriefError(err instanceof Error ? err.message : "公司情報查證失敗，請稍後再試。")
    } finally {
      setLoadingBrief(false)
    }
  }

  const companyInfo = detail?.company_info

  return (
    <Card
      interactive
      className="p-4 animate-fade-in-up cursor-pointer"
      onClick={toggleExpand}
    >
      <div className="flex flex-col sm:flex-row gap-4">
        <FitBadge score={m.fit_score} />
        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <a
              href={m.job.url}
              target="_blank"
              rel="noreferrer"
              onClick={(e) => e.stopPropagation()}
              className="font-medium text-slate-900 hover:text-brand-700 hover:underline rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300"
            >
              {m.job.title}
            </a>
            <Badge tone={m.job.source === "careers" ? "brand" : "slate"}>{SRC_LABEL[m.job.source] || m.job.source}</Badge>
            {workMode && <Badge tone={workMode.tone}>{workMode.label}</Badge>}
            {evidence && <Badge tone="slate">{evidence}</Badge>}
          </div>
          <p className="text-sm text-slate-600 mt-0.5">
            {m.job.company}
            {m.job.location ? `｜${m.job.location}` : ""}
            {m.job.salary ? `｜${m.job.salary}` : ""}
            {exp ? `｜${exp}` : ""}
          </p>
          {m.reason && <p className="text-sm text-slate-700 mt-1">{m.reason}</p>}
          {m.matched.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mt-2">
              {m.matched.map((t, k) => <Badge key={k} tone="emerald">{t}</Badge>)}
            </div>
          )}
          {m.gaps.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mt-1.5">
              {m.gaps.slice(0, 4).map((t, k) => <Badge key={k} tone="amber">待確認：{t}</Badge>)}
            </div>
          )}
        </div>
        <div className="shrink-0 flex flex-row sm:flex-col gap-2" onClick={(e) => e.stopPropagation()}>
          {allowPackageGeneration && (
            <Button size="sm" icon={Sparkles} loading={pending} onClick={() => onPick(m)} className="whitespace-nowrap">產生投遞包</Button>
          )}
          <a
            href={m.job.url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center justify-center gap-1 px-3 py-1.5 bg-slate-100 text-slate-600 rounded-lg text-sm hover:bg-slate-200 transition whitespace-nowrap focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300"
          >
            <ExternalLink className="w-3.5 h-3.5" />看原職缺
          </a>
          <button
            type="button"
            aria-expanded={expanded}
            onClick={toggleExpand}
            className="inline-flex items-center justify-center gap-1 px-3 py-1.5 bg-white border border-slate-200 text-slate-600 rounded-lg text-xs hover:bg-slate-50 transition whitespace-nowrap focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300"
          >
            {expanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            {expanded ? "收合詳情" : "展開詳情"}
          </button>
        </div>
      </div>

      {expanded && (
        <div
          className="mt-4 pt-4 border-t border-slate-100 space-y-4 cursor-default"
          onClick={(e) => e.stopPropagation()}
        >
          {loadingDetail && (
            <div className="flex items-center gap-2 text-sm text-slate-500 py-2">
              <Loader2 className="w-4 h-4 animate-spin text-brand-600" />
              <span>正在讀取公司簡介與完整職缺描述…</span>
            </div>
          )}

          {!loadingDetail && detailError && (
            <div className="rounded-lg border border-amber-200 bg-amber-50/70 p-3 text-xs text-amber-900 space-y-2">
              <div className="flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0 text-amber-600 mt-0.5" />
                <span>{detailError}</span>
              </div>
              {(m.job.snippet || m.job.requirements.length > 0) && (
                <div className="pt-1 border-t border-amber-200/70 text-slate-700 space-y-1">
                  {m.job.snippet && <p className="whitespace-pre-wrap">{m.job.snippet}</p>}
                  {m.job.requirements.length > 0 && (
                    <p className="text-slate-600">標籤／條件：{m.job.requirements.join("、")}</p>
                  )}
                </div>
              )}
            </div>
          )}

          {!loadingDetail && (
            <div className="rounded-lg bg-slate-50 border border-slate-200/80 p-3 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Building2 className="w-4 h-4 text-slate-600" />
                  <span className="text-sm font-semibold text-slate-800">{m.job.company || "公司介紹"}</span>
                  {companyInfo?.industry && <Badge tone="slate">{companyInfo.industry}</Badge>}
                  {companyInfo?.employees && <Badge tone="slate">{companyInfo.employees}</Badge>}
                </div>
                {m.job.company && !brief && (
                  <Button
                    size="sm"
                    variant="secondary"
                    icon={Search}
                    loading={loadingBrief}
                    onClick={handleResearchCompany}
                  >
                    AI 查證公司情報
                  </Button>
                )}
              </div>

              {companyInfo?.description && (
                <p className="text-xs text-slate-700 whitespace-pre-wrap leading-relaxed">
                  {companyInfo.description}
                </p>
              )}
              {!companyInfo?.description && detail?.structured_jd?.company_summary && (
                <p className="text-xs text-slate-700 whitespace-pre-wrap leading-relaxed">
                  {detail.structured_jd.company_summary}
                </p>
              )}
              {companyInfo?.product && (
                <p className="text-xs text-slate-700 whitespace-pre-wrap leading-relaxed">
                  <span className="font-medium text-slate-800">主要商品／服務：</span>
                  {companyInfo.product}
                </p>
              )}
              {!companyInfo?.description && !detail?.structured_jd?.company_summary && !companyInfo?.product && !brief && (
                <p className="text-xs text-slate-500">
                  此職缺來源未附帶公司業務簡介，可點右上「AI 查證公司情報」進行網路查證。
                </p>
              )}
              {briefError && <p className="text-xs text-rose-600">{briefError}</p>}
              {brief && <CompanyBriefPanel brief={brief} />}
            </div>
          )}

          {!loadingDetail && detail && (
            hasStructuredContent(detail.structured_jd) ? (
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-semibold text-slate-700 uppercase tracking-wide">職缺重點整理</h4>
                  <span className="text-[11px] text-slate-400">
                    {detail.structured_jd.formatter_mode === "llm" ? "AI 過濾整理" : "結構化整理"}
                  </span>
                </div>
                <StructuredJDSections s={detail.structured_jd} rawText={detail.text} />
              </div>
            ) : detail.text ? (
              <div className="space-y-1.5">
                <h4 className="text-xs font-semibold text-slate-700 uppercase tracking-wide">完整職缺描述</h4>
                <div className="rounded-lg border border-slate-200 bg-white p-3 text-sm text-slate-700 whitespace-pre-wrap leading-relaxed max-h-96 overflow-y-auto">
                  {detail.text}
                </div>
              </div>
            ) : null
          )}
        </div>
      )}
    </Card>
  )
}

// 可分頁的職缺清單；onPick 可為 async（抓完整 JD 時該卡按鈕顯示載入中）。
export function JobList({ matches, onPick, allowPackageGeneration = true }:
  {
    matches: JobMatch[]
    onPick: (m: JobMatch) => void | Promise<void>
    allowPackageGeneration?: boolean
  }) {
  const [page, setPage] = useState(1)
  const [pendingUrl, setPendingUrl] = useState("")
  // 新一輪結果（matches 參考改變）→ 在 render 期回到第 1 頁（React 官方「prop 改變時
  // 調整 state」做法：用 state 記錄上一批比對，免 effect、不讀寫 ref）。
  const [prevMatches, setPrevMatches] = useState(matches)
  if (prevMatches !== matches) {
    setPrevMatches(matches)
    setPage(1)
  }
  const totalPages = Math.max(1, Math.ceil(matches.length / PAGE_SIZE))
  const cur = Math.min(page, totalPages)
  const pageItems = getPaginationItems(cur, totalPages)

  async function handle(m: JobMatch) {
    if (pendingUrl) return  // 已有一張卡在抓 JD/開跑 → 忽略連點，避免同時觸發多條 pipeline
    setPendingUrl(m.job.url)
    try { await onPick(m) } finally { setPendingUrl("") }
  }

  return (
    <>
      <div className="space-y-3">
        {matches.slice((cur - 1) * PAGE_SIZE, cur * PAGE_SIZE).map((m, i) => (
          <JobCard
            key={m.job.url || `${m.job.title}-${m.job.company}-${i}`}
            m={m}
            onPick={handle}
            pending={!!pendingUrl && m.job.url === pendingUrl}
            allowPackageGeneration={allowPackageGeneration}
          />
        ))}
      </div>
      {matches.length > PAGE_SIZE && (
        <nav aria-label="職缺分頁"
          className="mt-5 flex flex-wrap items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white px-2 py-2 shadow-sm">
          <Button variant="secondary" size="sm" icon={ChevronLeft}
            aria-label="上一頁" title="上一頁"
            className="h-9 w-9 px-0" disabled={cur <= 1} onClick={() => setPage(Math.max(1, cur - 1))} />
          <div className="flex items-center gap-1">
            {pageItems.map((item, i) => item === "ellipsis" ? (
              <span key={`ellipsis-${i}`} aria-hidden="true"
                className="h-9 w-7 grid place-items-center text-sm text-slate-400">…</span>
            ) : (
              <button key={item} onClick={() => setPage(item)} aria-current={item === cur ? "page" : undefined}
                className={`h-9 min-w-9 rounded-md px-2 text-sm font-medium transition focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300 ${
                  item === cur ? "bg-brand-600 text-white shadow-sm" : "text-slate-600 hover:bg-slate-100"
                }`}>{item}</button>
            ))}
          </div>
          <Button variant="secondary" size="sm" icon={ChevronRight}
            aria-label="下一頁" title="下一頁"
            className="h-9 w-9 px-0" disabled={cur >= totalPages} onClick={() => setPage(Math.min(totalPages, cur + 1))} />
          <span className="basis-full text-center text-xs text-slate-500 sm:basis-auto sm:min-w-[4.5rem]">
            第 {cur} / {totalPages} 頁
          </span>
        </nav>
      )}
    </>
  )
}
