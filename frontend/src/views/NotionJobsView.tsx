import { useCallback, useEffect, useMemo, useState } from "react"
import type {
  CompanyBrief,
  JobDetailData,
  JobMatch,
  JobPosting,
  NotionJob,
  UserProfile,
} from "../types"
import { SRC_LABEL } from "../lib/sources"
import {
  fetchCompanyResearch,
  fetchJobDetail,
  getCachedCompanyBrief,
  getCachedJobDetail,
  seedCompanyBriefCache,
} from "../lib/jobDetails"
import { Card } from "../ui/Card"
import { Button } from "../ui/Button"
import { Badge } from "../ui/Badge"
import { EmptyState } from "../ui/EmptyState"
import {
  AlertTriangle,
  BookOpen,
  Building2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Loader2,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  Upload,
  X,
} from "../ui/icons"

type RecencyFilter = "all" | "7d" | "14d" | "30d" | "30d_plus"
type SortKey = "date_desc" | "fit_desc" | "priority"

const SOURCE_META: Record<string, { label: string; cls: string }> = {
  notion: { label: "Notion", cls: "bg-slate-900 text-white border-slate-900" },
  linkedin_mail: { label: "LinkedIn 信件", cls: "bg-sky-50 text-sky-800 border-sky-200" },
  mail: { label: "Email / Gmail", cls: "bg-blue-50 text-blue-800 border-blue-200" },
  threads: { label: "Threads", cls: "bg-purple-50 text-purple-800 border-purple-200" },
  line: { label: "LINE 群組", cls: "bg-emerald-50 text-emerald-800 border-emerald-200" },
  manual: { label: "手動收集", cls: "bg-slate-100 text-slate-700 border-slate-200" },
}

function getSourceMeta(source?: string) {
  const key = (source || "notion").trim().toLowerCase()
  if (SOURCE_META[key]) return SOURCE_META[key]
  return {
    label: SRC_LABEL[key] || source || "外部匯入",
    cls: "bg-indigo-50 text-indigo-800 border-indigo-200",
  }
}

function daysSince(dateStr: string): number | null {
  const s = (dateStr || "").trim()
  if (!s) return null
  const parsed = new Date(`${s}T00:00:00`)
  if (Number.isNaN(parsed.getTime())) return null
  const now = new Date()
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  return Math.max(0, Math.round((today.getTime() - parsed.getTime()) / (1000 * 60 * 60 * 24)))
}

function recencyMeta(dateStr: string) {
  const diff = daysSince(dateStr)
  if (diff === null) {
    return {
      label: "未標示開啟日期",
      cls: "bg-slate-100 text-slate-600 border-slate-200",
      dot: "bg-slate-400",
    }
  }
  if (diff <= 7) {
    return {
      label: `開啟於 ${dateStr}（${diff} 天前・近期職缺）`,
      cls: "bg-emerald-50 text-emerald-800 border-emerald-200",
      dot: "bg-emerald-500",
    }
  }
  if (diff <= 14) {
    return {
      label: `開啟於 ${dateStr}（${diff} 天前・兩週內）`,
      cls: "bg-sky-50 text-sky-800 border-sky-200",
      dot: "bg-sky-500",
    }
  }
  if (diff <= 30) {
    return {
      label: `開啟於 ${dateStr}（${diff} 天前）`,
      cls: "bg-slate-100 text-slate-700 border-slate-200",
      dot: "bg-slate-400",
    }
  }
  return {
    label: `開啟於 ${dateStr}（${diff} 天前・較久，建議確認）`,
    cls: "bg-amber-50 text-amber-800 border-amber-200",
    dot: "bg-amber-500",
  }
}

function computeFitScore(job: NotionJob): number {
  const s = job.skill_match ?? 0
  const e = job.experience_match ?? 0
  if (!s && !e) return 75
  if (s && e) return Math.round(((s + e) / 2) * 10)
  return Math.round((s || e) * 10)
}

function fitBand(score: number) {
  return score >= 80
    ? { label: "高", cls: "from-emerald-500 to-emerald-600" }
    : score >= 60
      ? { label: "中", cls: "from-amber-500 to-amber-600" }
      : { label: "低", cls: "from-slate-400 to-slate-500" }
}

function normalizeWorkMode(policy: string): JobPosting["work_mode"] {
  const lower = (policy || "").toLowerCase()
  if (lower === "remote") return "remote"
  if (lower === "hybrid") return "hybrid"
  if (lower === "on-site" || lower === "onsite") return "onsite"
  return "unknown"
}

function toJobMatch(job: NotionJob): JobMatch {
  const score = computeFitScore(job)
  const srcUrl = job.jd_url || job.source_url || job.notion_url || ""
  return {
    job: {
      source: job.source || "notion",
      title: job.title,
      company: job.company,
      location: job.location || null,
      salary: job.salary || null,
      url: srcUrl,
      snippet: job.transferable_experience || job.career_increment || job.jd_text || null,
      requirements: [...(job.target_career_path || []), ...(job.career_capital || [])],
      work_mode: normalizeWorkMode(job.remote_policy),
      work_mode_origin: job.remote_policy && job.remote_policy !== "Unknown" ? "source" : "unknown",
    },
    fit_score: score,
    matched: job.target_career_path || [],
    gaps: [job.experience_gap, job.knowledge_gap].filter(Boolean),
    reason: job.career_increment || job.transferable_experience || "",
    ranking_mode: "local",
  }
}

function buildSeedJdText(job: NotionJob, detail?: JobDetailData | null): string {
  if (detail?.text) return detail.text
  if (job.jd_text) return job.jd_text
  const srcMeta = getSourceMeta(job.source)
  const lines = [
    `職缺：${job.title}`,
    `公司：${job.company}`,
    `收集來源：${srcMeta.label}${job.source_note ? `（${job.source_note}）` : ""}`,
    job.location ? `地點：${job.location}` : "",
    job.remote_policy ? `工作型態：${job.remote_policy}` : "",
    job.salary ? `薪資：${job.salary}` : "",
    job.opened_at ? `職缺開啟日期：${job.opened_at}` : "",
    job.jd_url ? `職缺連結：${job.jd_url}` : "",
    job.transferable_experience ? `\n可轉移經驗：\n${job.transferable_experience}` : "",
    job.experience_gap ? `\nExperience Gap：\n${job.experience_gap}` : "",
    job.knowledge_gap ? `\nKnowledge Gap：\n${job.knowledge_gap}` : "",
    job.career_increment ? `\n職涯評估：\n${job.career_increment}` : "",
  ]
  return lines.filter(Boolean).join("\n")
}

function CompanyBriefPanel({ brief }: { brief: CompanyBrief }) {
  return (
    <div className="mt-2.5 rounded-lg border border-brand-100 bg-brand-50/40 p-3 text-xs text-slate-700 space-y-1.5">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="font-semibold text-brand-800">AI 公司情報（DB 保存 30 天）</span>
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

function NotionJobCard({
  job,
  briefFromParent,
  onBriefLoaded,
  onPick,
  onDelete,
}: {
  job: NotionJob
  briefFromParent: CompanyBrief | null
  onBriefLoaded: (company: string, brief: CompanyBrief) => void
  onPick: (jd: string, profile?: UserProfile | null, match?: JobMatch | null) => void
  onDelete: (id: number) => void
}) {
  const [expanded, setExpanded] = useState(false)
  const [detail, setDetail] = useState<JobDetailData | null>(() =>
    job.jd_url ? getCachedJobDetail(job.jd_url) || null : null,
  )
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [detailError, setDetailError] = useState("")
  const [localBrief, setLocalBrief] = useState<CompanyBrief | null>(() =>
    job.company_brief || getCachedCompanyBrief(job.company) || null,
  )
  const [loadingBrief, setLoadingBrief] = useState(false)
  const [briefError, setBriefError] = useState("")

  const effectiveBrief = briefFromParent || localBrief || job.company_brief || null
  const score = computeFitScore(job)
  const band = fitBand(score)
  const rec = recencyMeta(job.opened_at)
  const srcMeta = getSourceMeta(job.source)
  const originLink = job.source_url || job.notion_url || ""
  const originIsHttp = originLink.startsWith("http://") || originLink.startsWith("https://")

  async function toggleExpand() {
    const next = !expanded
    setExpanded(next)
    if (!next || detail || loadingDetail || !job.jd_url) return
    setLoadingDetail(true)
    setDetailError("")
    try {
      const res = await fetchJobDetail({ url: job.jd_url, company: job.company })
      setDetail(res)
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : "無法讀取原始 JD 內容，請點「看原職缺」查看。")
    } finally {
      setLoadingDetail(false)
    }
  }

  async function handleResearchCompany(forceRefresh = false) {
    if (!job.company || loadingBrief) return
    setLoadingBrief(true)
    setBriefError("")
    try {
      const res = await fetchCompanyResearch(job.company, fetch, { forceRefresh })
      setLocalBrief(res)
      onBriefLoaded(job.company, res)
    } catch (err) {
      setBriefError(err instanceof Error ? err.message : "公司情報查證失敗，請稍後再試。")
    } finally {
      setLoadingBrief(false)
    }
  }

  return (
    <Card interactive className="p-4 cursor-pointer" onClick={toggleExpand}>
      <div className="flex flex-col sm:flex-row gap-4">
        <div
          className={`shrink-0 w-14 h-14 rounded-xl bg-gradient-to-br ${band.cls} text-white grid place-items-center text-center`}
        >
          <div className="text-xl font-bold leading-none">{band.label}</div>
          <div className="text-[9px] opacity-90 mt-0.5">{score} 分</div>
        </div>

        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <a
              href={job.jd_url || (originIsHttp ? originLink : "#")}
              target={job.jd_url || originIsHttp ? "_blank" : undefined}
              rel="noreferrer"
              onClick={(e) => e.stopPropagation()}
              className="font-medium text-slate-900 hover:text-brand-700 hover:underline rounded"
            >
              {job.title}
            </a>
            <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium border ${srcMeta.cls}`}>
              {srcMeta.label}
            </span>
            <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${rec.cls}`}>
              <span className={`w-1.5 h-1.5 rounded-full ${rec.dot}`} />
              {rec.label}
            </span>
            {job.remote_policy && job.remote_policy !== "Unknown" && (
              <Badge tone={job.remote_policy === "Remote" ? "emerald" : job.remote_policy === "Hybrid" ? "brand" : "slate"}>
                {job.remote_policy}
              </Badge>
            )}
            {job.application_status && <Badge tone="brand">{job.application_status}</Badge>}
            {job.priority && (
              <Badge tone={job.priority === "High" ? "rose" : job.priority === "Medium" ? "amber" : "slate"}>
                {job.priority}
              </Badge>
            )}
            {effectiveBrief && <Badge tone="emerald">已存公司情報</Badge>}
          </div>

          <p className="text-sm text-slate-600 mt-0.5">
            {job.company}
            {job.location ? `｜${job.location}` : ""}
            {job.salary ? `｜${job.salary}` : ""}
            {job.source_note ? `｜來源備註：${job.source_note}` : ""}
          </p>

          {job.transferable_experience && (
            <p className="text-sm text-slate-700 mt-1 line-clamp-2">
              <span className="font-medium text-emerald-700">可轉移經驗：</span>
              {job.transferable_experience}
            </p>
          )}
          {!job.transferable_experience && job.jd_text && (
            <p className="text-sm text-slate-600 mt-1 line-clamp-2">
              {job.jd_text}
            </p>
          )}

          <div className="flex flex-wrap gap-1.5 mt-2">
            {job.target_career_path.map((p, idx) => (
              <Badge key={idx} tone="slate">{p}</Badge>
            ))}
            {job.experience_gap && (
              <Badge tone="amber">
                待確認：{job.experience_gap.slice(0, 48)}{job.experience_gap.length > 48 ? "…" : ""}
              </Badge>
            )}
          </div>
        </div>

        <div className="shrink-0 flex flex-row sm:flex-col gap-2" onClick={(e) => e.stopPropagation()}>
          <Button
            size="sm"
            icon={Sparkles}
            className="whitespace-nowrap"
            onClick={() => onPick(buildSeedJdText(job, detail), null, toJobMatch(job))}
          >
            產生投遞包
          </Button>
          {job.jd_url && (
            <a
              href={job.jd_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center justify-center gap-1 px-3 py-1.5 bg-slate-100 text-slate-600 rounded-lg text-sm hover:bg-slate-200 transition whitespace-nowrap"
            >
              <ExternalLink className="w-3.5 h-3.5" />看原職缺
            </a>
          )}
          <button
            type="button"
            aria-expanded={expanded}
            onClick={toggleExpand}
            className="inline-flex items-center justify-center gap-1 px-3 py-1.5 bg-white border border-slate-200 text-slate-600 rounded-lg text-xs hover:bg-slate-50 transition whitespace-nowrap"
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
          {/* 公司介紹與 AI 查證公司情報（30 天 DB 快取，同公司共用） */}
          <div className="rounded-lg bg-slate-50 border border-slate-200/80 p-3 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Building2 className="w-4 h-4 text-slate-600" />
                <span className="text-sm font-semibold text-slate-800">{job.company}</span>
                {detail?.company_info?.industry && <Badge tone="slate">{detail.company_info.industry}</Badge>}
                {detail?.company_info?.employees && <Badge tone="slate">{detail.company_info.employees}</Badge>}
              </div>
              {job.company && (
                <div className="flex items-center gap-2">
                  {!effectiveBrief ? (
                    <Button
                      size="sm"
                      variant="secondary"
                      icon={Search}
                      loading={loadingBrief}
                      onClick={() => handleResearchCompany(false)}
                    >
                      AI 查證公司情報
                    </Button>
                  ) : (
                    <Button
                      size="sm"
                      variant="ghost"
                      icon={RefreshCw}
                      loading={loadingBrief}
                      onClick={() => handleResearchCompany(true)}
                    >
                      重新查證
                    </Button>
                  )}
                </div>
              )}
            </div>

            {(job.company_summary || detail?.company_info?.description || detail?.structured_jd?.company_summary) && (
              <p className="text-xs text-slate-700 whitespace-pre-wrap leading-relaxed">
                {job.company_summary || detail?.company_info?.description || detail?.structured_jd?.company_summary}
              </p>
            )}
            {!job.company_summary && !detail?.company_info?.description && !effectiveBrief && (
              <p className="text-xs text-slate-500">
                可點右側「AI 查證公司情報」蒐集公司背景，查證結果會保存在本機 DB 30 天並自動套用到同公司的其他職缺。
              </p>
            )}
            {briefError && <p className="text-xs text-rose-600">{briefError}</p>}
            {effectiveBrief && <CompanyBriefPanel brief={effectiveBrief} />}
          </div>

          {(job.transferable_experience || job.experience_gap || job.knowledge_gap) && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              <div className="rounded-lg bg-emerald-50/50 border border-emerald-200/70 p-3 space-y-1">
                <div className="font-semibold text-emerald-800">可轉移經驗（Transferable Experience）</div>
                <p className="text-slate-700 leading-relaxed">{job.transferable_experience || "尚未填寫"}</p>
              </div>
              <div className="rounded-lg bg-amber-50/50 border border-amber-200/70 p-3 space-y-1">
                <div className="font-semibold text-amber-800">經驗與知識落差（Gap）</div>
                <p className="text-slate-700 leading-relaxed"><strong>Experience Gap：</strong>{job.experience_gap || "無"}</p>
                <p className="text-slate-700 leading-relaxed"><strong>Knowledge Gap：</strong>{job.knowledge_gap || "無"}</p>
              </div>
            </div>
          )}

          {job.jd_text && (
            <div className="rounded-lg border border-slate-200 bg-white p-3 space-y-1.5 text-xs text-slate-700">
              <div className="font-semibold text-slate-900">匯入職缺原文／貼文內容</div>
              <p className="whitespace-pre-wrap leading-relaxed max-h-56 overflow-y-auto">{job.jd_text}</p>
            </div>
          )}

          {job.career_increment && (
            <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs text-slate-700">
              <span className="font-semibold text-slate-800">職涯增量評估：</span>
              {job.career_increment}
            </div>
          )}

          {loadingDetail && (
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <Loader2 className="w-4 h-4 animate-spin text-brand-600" />
              <span>正在讀取原始職缺連結中的完整 JD…</span>
            </div>
          )}

          {!loadingDetail && detailError && (
            <div className="rounded-lg border border-amber-200 bg-amber-50/60 p-2.5 text-xs text-amber-900 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 text-amber-600 mt-0.5" />
              <span>{detailError}</span>
            </div>
          )}

          {!loadingDetail && detail?.structured_jd && (
            <div className="rounded-lg border border-slate-200 bg-white p-3 space-y-2 text-xs text-slate-700">
              {detail.structured_jd.salary && (
                <p><span className="font-semibold text-slate-900">薪資：</span>{detail.structured_jd.salary}</p>
              )}
              {detail.structured_jd.work_description.length > 0 && (
                <div>
                  <div className="font-semibold text-slate-900 mb-1">工作描述</div>
                  <ul className="list-disc pl-5 space-y-0.5">
                    {detail.structured_jd.work_description.map((w, i) => <li key={i}>{w}</li>)}
                  </ul>
                </div>
              )}
              {detail.structured_jd.requirements.length > 0 && (
                <div>
                  <div className="font-semibold text-slate-900 mb-1">條件要求</div>
                  <ul className="list-disc pl-5 space-y-0.5">
                    {detail.structured_jd.requirements.map((r, i) => <li key={i}>{r}</li>)}
                  </ul>
                </div>
              )}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2 text-xs pt-1">
            <div className="flex flex-wrap items-center gap-1.5">
              {job.career_capital.map((c, idx) => (
                <Badge key={idx} tone="brand">{c}</Badge>
              ))}
              {(job.skill_match !== null || job.experience_match !== null) && (
                <span className="text-slate-500">
                  Skill Match: <strong>{job.skill_match ?? "-"}</strong> / Exp Match: <strong>{job.experience_match ?? "-"}</strong>
                </span>
              )}
            </div>
            <div className="flex items-center gap-3">
              {originIsHttp && (
                <a
                  href={originLink}
                  target="_blank"
                  rel="noreferrer"
                  className="text-brand-600 hover:underline font-medium inline-flex items-center gap-1"
                >
                  開啟{srcMeta.label}原頁 <ExternalLink className="w-3 h-3" />
                </a>
              )}
              <button
                type="button"
                onClick={() => onDelete(job.id)}
                className="text-rose-600 hover:text-rose-700 inline-flex items-center gap-1"
              >
                <Trash2 className="w-3.5 h-3.5" />移除
              </button>
            </div>
          </div>
        </div>
      )}
    </Card>
  )
}

export function NotionJobsView({
  active,
  onPick,
}: {
  active: boolean
  onPick: (jd: string, profile?: UserProfile | null, match?: JobMatch | null) => void
}) {
  const [jobs, setJobs] = useState<NotionJob[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState("")
  const [query, setQuery] = useState("")
  const [recency, setRecency] = useState<RecencyFilter>("all")
  const [sourceFilter, setSourceFilter] = useState<string>("all")
  const [remoteFilter, setRemoteFilter] = useState<string>("all")
  const [statusFilter, setStatusFilter] = useState<string>("all")
  const [sortBy, setSortBy] = useState<SortKey>("date_desc")
  const [companyBriefs, setCompanyBriefs] = useState<Record<string, CompanyBrief>>({})

  const [importOpen, setImportOpen] = useState(false)
  const [importText, setImportText] = useState("")
  const [importBusy, setImportBusy] = useState(false)
  const [addOpen, setAddOpen] = useState(false)
  const [newForm, setNewForm] = useState({
    title: "",
    company: "",
    source: "notion",
    source_url: "",
    source_note: "",
    opened_at: new Date().toISOString().slice(0, 10),
    location: "",
    remote_policy: "Remote",
    jd_url: "",
    jd_text: "",
    priority: "Medium",
    application_status: "Researching",
  })

  const applyLoadedJobs = useCallback((list: NotionJob[]) => {
    setJobs(list)
    const seeded: Record<string, CompanyBrief> = {}
    for (const j of list) {
      if (j.company && j.company_brief) {
        seedCompanyBriefCache(j.company, j.company_brief)
        seeded[j.company.trim().toLowerCase()] = j.company_brief
      }
    }
    if (Object.keys(seeded).length > 0) {
      setCompanyBriefs((prev) => ({ ...prev, ...seeded }))
    }
  }, [])

  const loadJobs = useCallback(async () => {
    setLoading(true)
    setError("")
    try {
      const r = await fetch("/api/notion-jobs")
      const data = await r.json()
      applyLoadedJobs((data.jobs || []) as NotionJob[])
    } catch {
      setError("無法讀取匯入職缺列表")
    } finally {
      setLoading(false)
    }
  }, [applyLoadedJobs])

  useEffect(() => {
    if (!active) return
    let cancelled = false
    fetch("/api/notion-jobs")
      .then((r) => r.json())
      .then((data) => {
        if (!cancelled) applyLoadedJobs((data.jobs || []) as NotionJob[])
      })
      .catch(() => {
        if (!cancelled) setError("無法讀取匯入職缺列表")
      })
    return () => {
      cancelled = true
    }
  }, [active, applyLoadedJobs])

  function handleBriefLoaded(company: string, brief: CompanyBrief) {
    const key = company.trim().toLowerCase()
    setCompanyBriefs((prev) => ({ ...prev, [key]: brief }))
  }

  async function handleDelete(id: number) {
    const r = await fetch(`/api/notion-jobs/${id}`, { method: "DELETE" })
    if (r.ok) {
      setJobs((prev) => prev.filter((j) => j.id !== id))
    }
  }

  async function handleImportSubmit() {
    setImportBusy(true)
    setError("")
    try {
      const parsed = JSON.parse(importText)
      const items = Array.isArray(parsed) ? parsed : [parsed]
      const r = await fetch("/api/notion-jobs/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ items }),
      })
      if (!r.ok) {
        const err = await r.json().catch(() => ({}))
        throw new Error(err.error || "匯入失敗")
      }
      setImportOpen(false)
      setImportText("")
      await loadJobs()
    } catch (err) {
      setError(err instanceof Error ? err.message : "JSON 格式有誤")
    } finally {
      setImportBusy(false)
    }
  }

  async function handleCreateSubmit() {
    if (!newForm.title.trim()) return
    const r = await fetch("/api/notion-jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(newForm),
    })
    if (r.ok) {
      setAddOpen(false)
      setNewForm({
        title: "",
        company: "",
        source: "notion",
        source_url: "",
        source_note: "",
        opened_at: new Date().toISOString().slice(0, 10),
        location: "",
        remote_policy: "Remote",
        jd_url: "",
        jd_text: "",
        priority: "Medium",
        application_status: "Researching",
      })
      await loadJobs()
    }
  }

  const stats = useMemo(() => {
    let within7 = 0
    let within14 = 0
    let older30 = 0
    for (const j of jobs) {
      const d = daysSince(j.opened_at)
      if (d === null) continue
      if (d <= 7) within7 += 1
      if (d <= 14) within14 += 1
      if (d > 30) older30 += 1
    }
    return { total: jobs.length, within7, within14, older30 }
  }, [jobs])

  const availableSources = useMemo(() => {
    const s = new Set<string>(["notion", "linkedin_mail", "mail", "threads", "line"])
    for (const j of jobs) {
      if (j.source) s.add(j.source)
    }
    return [...s]
  }, [jobs])

  const statuses = useMemo(
    () => [...new Set(jobs.map((j) => j.application_status).filter(Boolean))],
    [jobs],
  )

  const visibleJobs = useMemo(() => {
    const q = query.trim().toLowerCase()
    const priorityRank: Record<string, number> = { High: 3, Medium: 2, Low: 1 }
    return jobs
      .filter((j) => {
        const d = daysSince(j.opened_at)
        if (recency === "7d" && (d === null || d > 7)) return false
        if (recency === "14d" && (d === null || d > 14)) return false
        if (recency === "30d" && (d === null || d > 30)) return false
        if (recency === "30d_plus" && (d === null || d <= 30)) return false
        if (sourceFilter !== "all" && (j.source || "notion") !== sourceFilter) return false
        if (remoteFilter !== "all" && j.remote_policy !== remoteFilter) return false
        if (statusFilter !== "all" && j.application_status !== statusFilter) return false
        if (q) {
          const hay = [
            j.title,
            j.company,
            j.location,
            j.source,
            j.source_note,
            j.transferable_experience,
            j.experience_gap,
            j.knowledge_gap,
            j.jd_text,
            ...j.target_career_path,
            ...j.career_capital,
          ]
            .join(" ")
            .toLowerCase()
          if (!hay.includes(q)) return false
        }
        return true
      })
      .sort((a, b) => {
        if (sortBy === "date_desc") {
          return (b.opened_at || "").localeCompare(a.opened_at || "") || b.id - a.id
        }
        if (sortBy === "fit_desc") {
          return computeFitScore(b) - computeFitScore(a)
        }
        return (
          (priorityRank[b.priority] || 0) - (priorityRank[a.priority] || 0)
          || (b.opened_at || "").localeCompare(a.opened_at || "")
        )
      })
  }, [jobs, query, recency, sourceFilter, remoteFilter, statusFilter, sortBy])

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-bold text-slate-900">匯入職缺</h1>
            <Badge tone="brand">多來源收集池</Badge>
          </div>
          <p className="text-sm text-slate-500 mt-1">
            獨立管理從 Notion、Gmail（LinkedIn 推薦信）、Threads、LINE 群組等來源匯入的職缺，依開啟日期判斷近期機會，同公司情報於 DB 保存 30 天共用。
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <Button size="sm" variant="secondary" icon={RefreshCw} loading={loading} onClick={loadJobs}>
            重新整理
          </Button>
          <Button size="sm" variant="secondary" icon={Upload} onClick={() => setImportOpen(true)}>
            匯入 JSON
          </Button>
          <Button size="sm" icon={Plus} onClick={() => setAddOpen(true)}>
            新增職缺
          </Button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <Card className="p-3.5">
          <div className="text-xs text-slate-500">已匯入職缺</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">{stats.total}</div>
        </Card>
        <Card
          interactive
          className={`p-3.5 cursor-pointer ${recency === "7d" ? "ring-2 ring-emerald-400" : ""}`}
          onClick={() => setRecency((r) => (r === "7d" ? "all" : "7d"))}
        >
          <div className="text-xs text-emerald-700 font-medium">近 7 天內開啟</div>
          <div className="text-2xl font-bold text-emerald-800 mt-1">{stats.within7}</div>
        </Card>
        <Card
          interactive
          className={`p-3.5 cursor-pointer ${recency === "14d" ? "ring-2 ring-sky-400" : ""}`}
          onClick={() => setRecency((r) => (r === "14d" ? "all" : "14d"))}
        >
          <div className="text-xs text-sky-700 font-medium">近 14 天內開啟</div>
          <div className="text-2xl font-bold text-sky-800 mt-1">{stats.within14}</div>
        </Card>
        <Card
          interactive
          className={`p-3.5 cursor-pointer ${recency === "30d_plus" ? "ring-2 ring-amber-400" : ""}`}
          onClick={() => setRecency((r) => (r === "30d_plus" ? "all" : "30d_plus"))}
        >
          <div className="text-xs text-amber-800 font-medium">超過 30 天（需確認）</div>
          <div className="text-2xl font-bold text-amber-900 mt-1">{stats.older30}</div>
        </Card>
      </div>

      <Card className="p-4 space-y-3">
        <div className="flex flex-col lg:flex-row lg:items-center gap-3 justify-between">
          <div className="relative flex-1 max-w-md">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="搜尋職稱、公司、來源備註、地點、技術或 Gap..."
              className="w-full rounded-lg border border-slate-300 bg-white pl-9 pr-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-brand-200"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-slate-500">排序：</span>
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as SortKey)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-brand-200"
            >
              <option value="date_desc">職缺開啟日期（最新優先）</option>
              <option value="fit_desc">適配分數（高 → 低）</option>
              <option value="priority">優先級（High → Low）</option>
            </select>
            <span className="text-xs text-slate-500 ml-1">
              顯示 {visibleJobs.length} / {jobs.length} 筆
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 pt-2 border-t border-slate-100 text-xs">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-slate-500 font-medium">來源：</span>
            <button
              type="button"
              onClick={() => setSourceFilter("all")}
              className={`px-2.5 py-1 rounded-lg border transition ${
                sourceFilter === "all"
                  ? "bg-brand-50 border-brand-300 text-brand-700 font-medium"
                  : "bg-white border-slate-200 text-slate-600 hover:bg-slate-50"
              }`}
            >
              全部來源
            </button>
            {availableSources.map((src) => (
              <button
                key={src}
                type="button"
                onClick={() => setSourceFilter(src)}
                className={`px-2.5 py-1 rounded-lg border transition ${
                  sourceFilter === src
                    ? "bg-brand-50 border-brand-300 text-brand-700 font-medium"
                    : "bg-white border-slate-200 text-slate-600 hover:bg-slate-50"
                }`}
              >
                {getSourceMeta(src).label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 pt-2 border-t border-slate-100 text-xs">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-slate-500 font-medium">開啟時間：</span>
            {([
              ["all", "全部"],
              ["7d", "近 7 天"],
              ["14d", "近 14 天"],
              ["30d", "近 30 天"],
              ["30d_plus", "超過 30 天"],
            ] as [RecencyFilter, string][]).map(([val, label]) => (
              <button
                key={val}
                type="button"
                onClick={() => setRecency(val)}
                className={`px-2.5 py-1 rounded-lg border transition ${
                  recency === val
                    ? "bg-brand-50 border-brand-300 text-brand-700 font-medium"
                    : "bg-white border-slate-200 text-slate-600 hover:bg-slate-50"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-slate-500 font-medium">工作型態：</span>
            {["all", "Remote", "Hybrid", "On-site"].map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => setRemoteFilter(mode)}
                className={`px-2.5 py-1 rounded-lg border transition ${
                  remoteFilter === mode
                    ? "bg-brand-50 border-brand-300 text-brand-700 font-medium"
                    : "bg-white border-slate-200 text-slate-600 hover:bg-slate-50"
                }`}
              >
                {mode === "all" ? "全部" : mode}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-1.5">
            <span className="text-slate-500 font-medium">狀態：</span>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs focus:outline-none focus:ring-2 focus:ring-brand-200"
            >
              <option value="all">全部狀態</option>
              {statuses.map((st) => (
                <option key={st} value={st}>{st}</option>
              ))}
            </select>
          </div>
        </div>
      </Card>

      {visibleJobs.length === 0 ? (
        <EmptyState
          icon={BookOpen}
          title={jobs.length === 0 ? "尚未匯入外部收集職缺" : "沒有符合篩選條件的職缺"}
          desc={
            jobs.length === 0
              ? "可請 AI Agent 呼叫 MCP（get_job_import_spec / import_collected_jobs）從 Notion、Gmail、Threads 或 LINE 群組匯入，或點右上「匯入 JSON」/「新增職缺」。"
              : "試著放寬來源、開啟時間範圍、工作型態或搜尋關鍵字。"
          }
        />
      ) : (
        <div className="space-y-3">
          {visibleJobs.map((job) => (
            <NotionJobCard
              key={job.id}
              job={job}
              briefFromParent={companyBriefs[(job.company || "").trim().toLowerCase()] || null}
              onBriefLoaded={handleBriefLoaded}
              onPick={onPick}
              onDelete={handleDelete}
            />
          ))}
        </div>
      )}

      {importOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-[1px] grid place-items-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl max-w-xl w-full p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">匯入外部收集職缺 JSON</h3>
              <button type="button" onClick={() => setImportOpen(false)} className="text-slate-400 hover:text-slate-600 p-1">
                <X className="w-4 h-4" />
              </button>
            </div>
            <p className="text-xs text-slate-600 leading-relaxed">
              支援多來源欄位：`source`（`notion` / `linkedin_mail` / `mail` / `threads` / `line` / 自訂代碼）、`source_url`、`source_note`、`opened_at`（`YYYY-MM-DD`）、`jd_url`、`jd_text`。外部 AI Agent 亦可直接呼叫 MCP `get_job_import_spec` 與 `import_collected_jobs`。
            </p>
            <textarea
              rows={7}
              value={importText}
              onChange={(e) => setImportText(e.target.value)}
              className="w-full rounded-lg border border-slate-300 p-2.5 text-xs font-mono focus:outline-none focus:ring-2 focus:ring-brand-200"
              placeholder='[{"title": "Senior Backend Engineer", "company": "Stripe", "source": "linkedin_mail", "source_note": "Gmail Job Alert", "opened_at": "2026-12-08", "remote_policy": "Remote"}]'
            />
            <div className="flex justify-end gap-2">
              <Button size="sm" variant="secondary" onClick={() => setImportOpen(false)}>取消</Button>
              <Button size="sm" loading={importBusy} onClick={handleImportSubmit}>確認匯入</Button>
            </div>
          </div>
        </div>
      )}

      {addOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-[1px] grid place-items-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl max-w-lg w-full p-5 space-y-3 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">新增匯入職缺</h3>
              <button type="button" onClick={() => setAddOpen(false)} className="text-slate-400 hover:text-slate-600 p-1">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
              <div className="sm:col-span-2">
                <label className="block text-xs font-medium text-slate-600 mb-1">職缺名稱 *</label>
                <input
                  type="text"
                  value={newForm.title}
                  onChange={(e) => setNewForm((f) => ({ ...f, title: e.target.value }))}
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">公司</label>
                <input
                  type="text"
                  value={newForm.company}
                  onChange={(e) => setNewForm((f) => ({ ...f, company: e.target.value }))}
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">收集來源</label>
                <select
                  value={newForm.source}
                  onChange={(e) => setNewForm((f) => ({ ...f, source: e.target.value }))}
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                >
                  <option value="notion">Notion</option>
                  <option value="linkedin_mail">LinkedIn 信件 (Gmail)</option>
                  <option value="mail">Email / Gmail</option>
                  <option value="threads">Threads</option>
                  <option value="line">LINE 群組</option>
                  <option value="manual">手動收集</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">職缺開啟／發現日期</label>
                <input
                  type="date"
                  value={newForm.opened_at}
                  onChange={(e) => setNewForm((f) => ({ ...f, opened_at: e.target.value }))}
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">工作型態</label>
                <select
                  value={newForm.remote_policy}
                  onChange={(e) => setNewForm((f) => ({ ...f, remote_policy: e.target.value }))}
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                >
                  <option value="Remote">Remote</option>
                  <option value="Hybrid">Hybrid</option>
                  <option value="On-site">On-site</option>
                  <option value="Unknown">Unknown</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">地點</label>
                <input
                  type="text"
                  value={newForm.location}
                  onChange={(e) => setNewForm((f) => ({ ...f, location: e.target.value }))}
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">來源備註（選填）</label>
                <input
                  type="text"
                  placeholder="例：TW Backend LINE 群組"
                  value={newForm.source_note}
                  onChange={(e) => setNewForm((f) => ({ ...f, source_note: e.target.value }))}
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-xs font-medium text-slate-600 mb-1">JD URL（選填）</label>
                <input
                  type="url"
                  value={newForm.jd_url}
                  onChange={(e) => setNewForm((f) => ({ ...f, jd_url: e.target.value }))}
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-xs font-medium text-slate-600 mb-1">貼文／信件職缺原文（無 JD URL 時建議填寫）</label>
                <textarea
                  rows={3}
                  value={newForm.jd_text}
                  onChange={(e) => setNewForm((f) => ({ ...f, jd_text: e.target.value }))}
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button size="sm" variant="secondary" onClick={() => setAddOpen(false)}>取消</Button>
              <Button size="sm" onClick={handleCreateSubmit}>儲存</Button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
