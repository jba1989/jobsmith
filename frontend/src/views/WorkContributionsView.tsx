import { useEffect, useMemo, useState } from "react"
import type { Contribution, ContributionStory } from "../types"
import { Card } from "../ui/Card"
import { Button } from "../ui/Button"
import { Badge } from "../ui/Badge"
import { EmptyState } from "../ui/EmptyState"
import {
  BookOpen,
  ChevronDown,
  ExternalLink,
  Pencil,
  Plus,
  Search,
  Trash2,
  Trophy,
  Upload,
  X,
} from "../ui/icons"

const VALUE_LABELS: Record<number, string> = {
  5: "核心代表作",
  4: "高價值",
  3: "中階影響",
  2: "常規改進",
  1: "日常維護",
}

function valueBadgeClass(v: number): string {
  if (v === 5) return "bg-brand-600 text-white shadow-sm"
  if (v === 4) return "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
  if (v === 3) return "bg-amber-50 text-amber-700 ring-1 ring-amber-200"
  return "bg-slate-100 text-slate-600 ring-1 ring-slate-200"
}

interface FormState {
  id?: number
  company: string
  role: string
  project: string
  value: number
  senior_story: boolean
  title: string
  impact: string
  categoriesText: string
  skillsText: string
  issue_url: string
  storySummary: string
  storyHooksText: string
  storyQa: string
}

const EMPTY_FORM: FormState = {
  company: "",
  role: "",
  project: "",
  value: 5,
  senior_story: false,
  title: "",
  impact: "",
  categoriesText: "",
  skillsText: "",
  issue_url: "",
  storySummary: "",
  storyHooksText: "",
  storyQa: "",
}

function splitTags(text: string): string[] {
  return text
    .split(/[,，、]/)
    .map((s) => s.trim())
    .filter(Boolean)
}

function toFormState(item: Contribution): FormState {
  return {
    id: item.id,
    company: item.company,
    role: item.role,
    project: item.project,
    value: item.value,
    senior_story: item.senior_story,
    title: item.title,
    impact: item.impact,
    categoriesText: item.categories.join(", "),
    skillsText: item.skills.join(", "),
    issue_url: item.issue_url,
    storySummary: item.story?.summary ?? "",
    storyHooksText: item.story?.hooks.join("\n") ?? "",
    storyQa: item.story?.qa ?? "",
  }
}

export function WorkContributionsView({ active }: { active: boolean }) {
  const [items, setItems] = useState<Contribution[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [searchTerm, setSearchTerm] = useState("")
  const [selectedVals, setSelectedVals] = useState<number[]>([])
  const [seniorOnly, setSeniorOnly] = useState(false)
  const [collapsedCompanies, setCollapsedCompanies] = useState<Record<string, boolean>>({})
  const [expandedStories, setExpandedStories] = useState<Record<number, boolean>>({})

  const [formOpen, setFormOpen] = useState(false)
  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [saving, setSaving] = useState(false)

  const [importOpen, setImportOpen] = useState(false)
  const [importText, setImportText] = useState("")
  const [importing, setImporting] = useState(false)

  async function refresh() {
    setLoading(true)
    setError(null)
    try {
      const res = await fetch("/api/contributions")
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || "無法載入工作貢獻")
      setItems(data.contributions || [])
    } catch (err) {
      setError(err instanceof Error ? err.message : "載入失敗")
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (active) refresh()
  }, [active])

  const filtered = useMemo(() => {
    const q = searchTerm.trim().toLowerCase()
    return items.filter((item) => {
      if (selectedVals.length > 0 && !selectedVals.includes(item.value)) return false
      if (seniorOnly && !item.senior_story) return false
      if (q) {
        const hay = [
          item.title,
          item.impact,
          item.company,
          item.project,
          item.role,
          ...item.categories,
          ...item.skills,
        ]
          .join(" ")
          .toLowerCase()
        if (!hay.includes(q)) return false
      }
      return true
    })
  }, [items, searchTerm, selectedVals, seniorOnly])

  const grouped = useMemo(() => {
    const order: string[] = []
    const byCompany: Record<string, Contribution[]> = {}
    for (const item of filtered) {
      if (!byCompany[item.company]) {
        byCompany[item.company] = []
        order.push(item.company)
      }
      byCompany[item.company].push(item)
    }
    return order.map((company) => ({
      company,
      items: byCompany[company].slice().sort((a, b) => b.value - a.value || b.id - a.id),
    }))
  }, [filtered])

  const stats = useMemo(
    () => ({
      total: filtered.length,
      five: filtered.filter((i) => i.value === 5).length,
      senior: filtered.filter((i) => i.senior_story).length,
      companies: grouped.length,
    }),
    [filtered, grouped],
  )

  function toggleValFilter(val: number) {
    setSelectedVals((prev) =>
      prev.includes(val) ? prev.filter((v) => v !== val) : [...prev, val],
    )
  }

  function toggleCompany(company: string) {
    setCollapsedCompanies((prev) => ({ ...prev, [company]: !prev[company] }))
  }

  function toggleStory(id: number) {
    setExpandedStories((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  function openNew() {
    setForm(EMPTY_FORM)
    setFormOpen(true)
  }

  function openEdit(item: Contribution) {
    setForm(toFormState(item))
    setFormOpen(true)
  }

  async function saveForm(e: React.FormEvent) {
    e.preventDefault()
    if (!form.title.trim() || !form.company.trim()) return
    setSaving(true)
    setError(null)
    const hooks = form.storyHooksText
      .split("\n")
      .map((s) => s.trim())
      .filter(Boolean)
    const story: ContributionStory | null =
      form.storySummary.trim() || hooks.length > 0 || form.storyQa.trim()
        ? { summary: form.storySummary.trim(), hooks, qa: form.storyQa.trim() }
        : null

    const payload = {
      company: form.company.trim(),
      role: form.role.trim(),
      project: form.project.trim(),
      value: form.value,
      senior_story: form.senior_story,
      title: form.title.trim(),
      impact: form.impact.trim(),
      categories: splitTags(form.categoriesText),
      skills: splitTags(form.skillsText),
      issue_url: form.issue_url.trim(),
      story,
    }

    try {
      const url = form.id ? `/api/contributions/${form.id}` : "/api/contributions"
      const method = form.id ? "PUT" : "POST"
      const res = await fetch(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || "儲存失敗")
      setFormOpen(false)
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : "儲存失敗")
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete(item: Contribution) {
    if (!window.confirm(`確定要刪除「${item.title}」嗎？`)) return
    try {
      const res = await fetch(`/api/contributions/${item.id}`, { method: "DELETE" })
      if (!res.ok) throw new Error("刪除失敗")
      setItems((prev) => prev.filter((x) => x.id !== item.id))
    } catch (err) {
      setError(err instanceof Error ? err.message : "刪除失敗")
    }
  }

  async function handleImport(e: React.FormEvent) {
    e.preventDefault()
    setImporting(true)
    setError(null)
    try {
      const parsed = JSON.parse(importText)
      const list = Array.isArray(parsed) ? parsed : parsed.items
      if (!Array.isArray(list)) throw new Error("JSON 必須為陣列或包含 items 陣列")
      const res = await fetch("/api/contributions/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ items: list }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || "匯入失敗")
      setImportOpen(false)
      setImportText("")
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : "JSON 格式或匯入錯誤")
    } finally {
      setImporting(false)
    }
  }

  return (
    <div className="space-y-5">
      {/* Page Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <h1 className="text-xl font-bold tracking-tight text-slate-900">工作貢獻庫</h1>
            <Badge tone="brand">依公司分組 · 價值 5 → 1</Badge>
          </div>
          <p className="text-xs sm:text-sm text-slate-500">
            彙整歷年開發 Issue 與高價值技術貢獻，依公司分組並按價值評分由高到低排序；可展開查看量化 Impact 與 Senior 面試敘事素材。
          </p>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <Button variant="secondary" size="sm" icon={Upload} onClick={() => setImportOpen(true)}>
            匯入 JSON
          </Button>
          <Button variant="primary" size="sm" icon={Plus} onClick={openNew}>
            新增 Issue
          </Button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700 flex items-center justify-between gap-2">
          <span>{error}</span>
          <button type="button" onClick={() => setError(null)} className="text-rose-500 hover:text-rose-700">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Summary KPI Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <Card className="px-4 py-3">
          <div className="text-xs text-slate-500">總貢獻筆數</div>
          <div className="text-xl font-bold tabular-nums text-slate-900 mt-0.5">{stats.total}</div>
        </Card>
        <Card className="px-4 py-3">
          <div className="text-xs text-slate-500">5 分核心戰績</div>
          <div className="text-xl font-bold tabular-nums text-brand-600 mt-0.5">{stats.five}</div>
        </Card>
        <Card className="px-4 py-3">
          <div className="text-xs text-slate-500">Senior 敘事案例</div>
          <div className="text-xl font-bold tabular-nums text-emerald-600 mt-0.5">{stats.senior}</div>
        </Card>
        <Card className="px-4 py-3">
          <div className="text-xs text-slate-500">涵蓋公司</div>
          <div className="text-xl font-bold tabular-nums text-slate-900 mt-0.5">{stats.companies}</div>
        </Card>
      </div>

      {/* Filter Bar */}
      <Card className="p-3 flex flex-col sm:flex-row sm:items-center gap-2.5">
        <div className="relative flex-1 min-w-0">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="搜尋貢獻標題、Impact、專案、技術關鍵字..."
            className="w-full rounded-lg border border-slate-200 bg-slate-50/60 pl-9 pr-3 py-1.5 text-xs text-slate-800 focus:bg-white focus:outline-none focus:ring-2 focus:ring-brand-300"
          />
        </div>

        <div className="flex items-center gap-1 overflow-x-auto whitespace-nowrap pb-0.5 sm:pb-0">
          <span className="text-xs text-slate-500 mr-1">價值：</span>
          <button
            type="button"
            aria-pressed={selectedVals.length === 0}
            onClick={() => setSelectedVals([])}
            className={`px-2.5 py-1 rounded-md text-xs font-medium transition ${
              selectedVals.length === 0
                ? "bg-brand-600 text-white"
                : "bg-slate-50 text-slate-600 border border-slate-200 hover:bg-slate-100"
            }`}
          >
            全部
          </button>
          {([5, 4, 3, 2, 1] as const).map((val) => {
            const isSelected = selectedVals.includes(val)
            return (
              <button
                key={val}
                type="button"
                aria-pressed={isSelected}
                onClick={() => toggleValFilter(val)}
                className={`px-2.5 py-1 rounded-md text-xs font-medium transition ${
                  isSelected
                    ? "bg-brand-600 text-white"
                    : "bg-slate-50 text-slate-600 border border-slate-200 hover:bg-slate-100"
                }`}
              >
                {val}★
              </button>
            )
          })}
        </div>

        <label className="inline-flex items-center gap-1.5 text-xs text-slate-700 cursor-pointer shrink-0 select-none">
          <input
            type="checkbox"
            checked={seniorOnly}
            onChange={(e) => setSeniorOnly(e.target.checked)}
            className="accent-brand-600 rounded"
          />
          <span>只看 Senior 敘事</span>
        </label>
      </Card>

      {/* Company Groups */}
      {loading && items.length === 0 ? (
        <Card className="p-8 text-center text-xs text-slate-500">載入工作貢獻中...</Card>
      ) : grouped.length === 0 ? (
        <Card className="p-6">
          <EmptyState
            icon={Trophy}
            title={items.length === 0 ? "尚未建立任何工作貢獻" : "沒有符合條件的貢獻紀錄"}
            desc={
              items.length === 0
                ? "你可以點擊右上方「新增 Issue」手動建立，或用「匯入 JSON」批次匯入 Notion 經歷。"
                : "請嘗試調整價值評分或搜尋關鍵字。"
            }
            action={
              items.length === 0 ? (
                <Button variant="primary" size="sm" icon={Plus} onClick={openNew}>
                  新增第一筆貢獻
                </Button>
              ) : undefined
            }
          />
        </Card>
      ) : (
        <div className="space-y-5">
          {grouped.map(({ company, items: groupItems }) => {
            const isCollapsed = Boolean(collapsedCompanies[company])
            const roleText = groupItems.find((i) => i.role)?.role || ""
            const breakdown = [5, 4, 3, 2, 1]
              .map((v) => ({ v, c: groupItems.filter((i) => i.value === v).length }))
              .filter((x) => x.c > 0)

            return (
              <Card key={company} className="overflow-hidden">
                <button
                  type="button"
                  onClick={() => toggleCompany(company)}
                  className="w-full flex flex-wrap items-center justify-between gap-2 px-4 py-3 bg-slate-50/80 border-b border-slate-200/80 text-left hover:bg-slate-100/70 transition"
                >
                  <div className="flex items-center gap-2.5">
                    <span className="w-8 h-8 rounded-lg bg-brand-100 text-brand-700 font-bold text-xs flex items-center justify-center shrink-0">
                      {company.slice(0, 1).toUpperCase()}
                    </span>
                    <div>
                      <div className="flex items-center gap-2">
                        <h2 className="text-sm sm:text-base font-bold text-slate-900">{company}</h2>
                        <span className="text-xs text-slate-500">({groupItems.length} 筆)</span>
                      </div>
                      {roleText && <div className="text-xs text-slate-500">{roleText}</div>}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="hidden sm:flex items-center gap-1">
                      {breakdown.map((x) => (
                        <span
                          key={x.v}
                          className="px-2 py-0.5 rounded text-xs bg-white border border-slate-200 text-slate-600 tabular-nums"
                        >
                          {x.v}★ ×{x.c}
                        </span>
                      ))}
                    </div>
                    <ChevronDown
                      className={`w-4 h-4 text-slate-400 transition-transform ${
                        isCollapsed ? "-rotate-90" : ""
                      }`}
                    />
                  </div>
                </button>

                {!isCollapsed && (
                  <div className="divide-y divide-slate-200/80">
                    {groupItems.map((item) => {
                      const storyOpen = Boolean(expandedStories[item.id])
                      return (
                        <article key={item.id} className="p-4 hover:bg-slate-50/50 transition">
                          <div className="flex items-start gap-3.5">
                            {/* Value Score Badge (5 -> 1) */}
                            <div className="shrink-0 flex flex-col items-center">
                              <div
                                className={`w-10 h-10 rounded-xl flex flex-col items-center justify-center font-bold ${valueBadgeClass(
                                  item.value,
                                )}`}
                              >
                                <span className="text-sm leading-none tabular-nums">{item.value}</span>
                                <span className="text-[11px] leading-none opacity-80 mt-0.5">★</span>
                              </div>
                              <span className="text-xs text-slate-500 mt-1 whitespace-nowrap">
                                {VALUE_LABELS[item.value] || ""}
                              </span>
                            </div>

                            {/* Body */}
                            <div className="flex-1 min-w-0 space-y-2">
                              <div className="flex flex-wrap items-start justify-between gap-2">
                                <h3 className="text-sm font-semibold text-slate-900 leading-snug">
                                  {item.title}
                                </h3>
                                <div className="flex items-center gap-1.5 shrink-0 flex-wrap">
                                  {item.senior_story && (
                                    <Badge tone="brand">
                                      <BookOpen className="w-3 h-3" />
                                      Senior 故事
                                    </Badge>
                                  )}
                                  {item.project && (
                                    <span className="rounded-md bg-slate-100 border border-slate-200 px-2 py-0.5 text-xs text-slate-600">
                                      {item.project}
                                    </span>
                                  )}
                                  {item.issue_url && (
                                    <a
                                      href={item.issue_url}
                                      target="_blank"
                                      rel="noreferrer"
                                      className="p-1 rounded-md text-slate-400 hover:text-brand-600 hover:bg-brand-50 transition"
                                      title="開啟原始連結"
                                    >
                                      <ExternalLink className="w-3.5 h-3.5" />
                                    </a>
                                  )}
                                  <button
                                    type="button"
                                    onClick={() => openEdit(item)}
                                    className="p-1 rounded-md text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition"
                                    title="編輯"
                                  >
                                    <Pencil className="w-3.5 h-3.5" />
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => handleDelete(item)}
                                    className="p-1 rounded-md text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
                                    title="刪除"
                                  >
                                    <Trash2 className="w-3.5 h-3.5" />
                                  </button>
                                </div>
                              </div>

                              {item.impact && (
                                <p className="text-xs text-slate-600 leading-relaxed">
                                  <strong className="text-slate-800 font-medium">Impact：</strong>
                                  {item.impact}
                                </p>
                              )}

                              <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
                                <div className="flex flex-wrap items-center gap-1.5">
                                  {item.categories.map((cat) => (
                                    <Badge key={cat} tone="amber">
                                      {cat}
                                    </Badge>
                                  ))}
                                  {item.skills.map((skill) => (
                                    <span
                                      key={skill}
                                      className="rounded px-2 py-0.5 text-xs bg-slate-50 border border-slate-200 text-slate-600"
                                    >
                                      {skill}
                                    </span>
                                  ))}
                                </div>
                                {item.story && (
                                  <button
                                    type="button"
                                    onClick={() => toggleStory(item.id)}
                                    className="text-xs font-medium text-brand-600 hover:text-brand-700 hover:underline shrink-0"
                                  >
                                    {storyOpen ? "收合面試素材 ▲" : "展開面試素材 ▼"}
                                  </button>
                                )}
                              </div>

                              {item.story && storyOpen && (
                                <div className="mt-2.5 rounded-lg border border-brand-200 bg-brand-50/50 p-3 space-y-2 text-xs">
                                  {item.story.summary && (
                                    <div>
                                      <div className="font-semibold text-brand-700 mb-1">
                                        30–60 秒口頭敘事
                                      </div>
                                      <p className="text-slate-800 leading-relaxed">{item.story.summary}</p>
                                    </div>
                                  )}
                                  {item.story.hooks.length > 0 && (
                                    <div>
                                      <div className="font-semibold text-brand-700 mb-1">
                                        刻意留下的面試鉤子
                                      </div>
                                      <ul className="list-disc pl-4 space-y-0.5 text-slate-600">
                                        {item.story.hooks.map((h, idx) => (
                                          <li key={idx}>{h}</li>
                                        ))}
                                      </ul>
                                    </div>
                                  )}
                                  {item.story.qa && (
                                    <div>
                                      <span className="font-semibold text-brand-700">追問準備：</span>
                                      <span className="text-slate-600">{item.story.qa}</span>
                                    </div>
                                  )}
                                </div>
                              )}
                            </div>
                          </div>
                        </article>
                      )
                    })}
                  </div>
                )}
              </Card>
            )
          })}
        </div>
      )}

      {/* Create / Edit Modal */}
      {formOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <Card className="w-full max-w-2xl max-h-[90vh] overflow-y-auto p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <h2 className="text-base font-bold text-slate-900">
                {form.id ? "編輯工作貢獻" : "新增工作貢獻"}
              </h2>
              <button
                type="button"
                onClick={() => setFormOpen(false)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={saveForm} className="space-y-3 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <label className="space-y-1 block">
                  <span className="font-medium text-slate-700">公司 *</span>
                  <input
                    required
                    value={form.company}
                    onChange={(e) => setForm({ ...form, company: e.target.value })}
                    placeholder="Synology / Binflux"
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-300"
                  />
                </label>
                <label className="space-y-1 block">
                  <span className="font-medium text-slate-700">專案 / 系統</span>
                  <input
                    value={form.project}
                    onChange={(e) => setForm({ ...form, project: e.target.value })}
                    placeholder="syno_mrp"
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-300"
                  />
                </label>
                <label className="space-y-1 block">
                  <span className="font-medium text-slate-700">職稱 / 角色</span>
                  <input
                    value={form.role}
                    onChange={(e) => setForm({ ...form, role: e.target.value })}
                    placeholder="Backend / Senior Engineer"
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-300"
                  />
                </label>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
                <label className="sm:col-span-3 space-y-1 block">
                  <span className="font-medium text-slate-700">Issue / Achievement 標題 *</span>
                  <input
                    required
                    value={form.title}
                    onChange={(e) => setForm({ ...form, title: e.target.value })}
                    placeholder="例：BOM 查詢兩階段重寫，消除 1.1GB temp 檔案爆量風險"
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-300"
                  />
                </label>
                <label className="space-y-1 block">
                  <span className="font-medium text-slate-700">價值評分 (5→1)</span>
                  <select
                    value={form.value}
                    onChange={(e) => setForm({ ...form, value: Number(e.target.value) })}
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 bg-white focus:outline-none focus:ring-2 focus:ring-brand-300"
                  >
                    {[5, 4, 3, 2, 1].map((v) => (
                      <option key={v} value={v}>
                        {v}★ - {VALUE_LABELS[v]}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              <label className="space-y-1 block">
                <span className="font-medium text-slate-700">Impact / Metric</span>
                <textarea
                  rows={2}
                  value={form.impact}
                  onChange={(e) => setForm({ ...form, impact: e.target.value })}
                  placeholder="量化成果與工程影響..."
                  className="w-full rounded-lg border border-slate-200 px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-300"
                />
              </label>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <label className="space-y-1 block">
                  <span className="font-medium text-slate-700">分類（逗號分隔）</span>
                  <input
                    value={form.categoriesText}
                    onChange={(e) => setForm({ ...form, categoriesText: e.target.value })}
                    placeholder="效能優化, 架構重構"
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-300"
                  />
                </label>
                <label className="space-y-1 block">
                  <span className="font-medium text-slate-700">技能標籤（逗號分隔）</span>
                  <input
                    value={form.skillsText}
                    onChange={(e) => setForm({ ...form, skillsText: e.target.value })}
                    placeholder="PostgreSQL, Laravel, PHP"
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-300"
                  />
                </label>
              </div>

              <label className="space-y-1 block">
                <span className="font-medium text-slate-700">原始連結（Notion / GitLab URL）</span>
                <input
                  value={form.issue_url}
                  onChange={(e) => setForm({ ...form, issue_url: e.target.value })}
                  placeholder="https://..."
                  className="w-full rounded-lg border border-slate-200 px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-300"
                />
              </label>

              <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 space-y-2.5">
                <label className="inline-flex items-center gap-2 font-medium text-slate-800 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={form.senior_story}
                    onChange={(e) => setForm({ ...form, senior_story: e.target.checked })}
                    className="accent-brand-600 rounded"
                  />
                  <span>標記為 Senior 敘事案例（附口頭面試素材）</span>
                </label>

                <label className="space-y-1 block">
                  <span className="font-medium text-slate-700">30–60 秒口頭敘事</span>
                  <textarea
                    rows={3}
                    value={form.storySummary}
                    onChange={(e) => setForm({ ...form, storySummary: e.target.value })}
                    placeholder="問題長什麼樣子 → 怎麼構思解法 → 為什麼選這個方法 → 權衡..."
                    className="w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-300"
                  />
                </label>

                <label className="space-y-1 block">
                  <span className="font-medium text-slate-700">刻意留下的面試鉤子（每行一條）</span>
                  <textarea
                    rows={2}
                    value={form.storyHooksText}
                    onChange={(e) => setForm({ ...form, storyHooksText: e.target.value })}
                    placeholder="例：OR → UNION 的診斷其實對，但解法反而更糟。"
                    className="w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-300"
                  />
                </label>

                <label className="space-y-1 block">
                  <span className="font-medium text-slate-700">面試官追問準備</span>
                  <textarea
                    rows={2}
                    value={form.storyQa}
                    onChange={(e) => setForm({ ...form, storyQa: e.target.value })}
                    placeholder="追問重點與回答方向..."
                    className="w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-300"
                  />
                </label>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <Button variant="secondary" size="sm" type="button" onClick={() => setFormOpen(false)}>
                  取消
                </Button>
                <Button variant="primary" size="sm" type="submit" loading={saving}>
                  {form.id ? "儲存變更" : "建立貢獻"}
                </Button>
              </div>
            </form>
          </Card>
        </div>
      )}

      {/* Import JSON Modal */}
      {importOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <Card className="w-full max-w-xl p-5 space-y-3">
            <div className="flex items-center justify-between border-b border-slate-200 pb-2.5">
              <h2 className="text-base font-bold text-slate-900">批次匯入工作貢獻 (JSON)</h2>
              <button
                type="button"
                onClick={() => setImportOpen(false)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <p className="text-xs text-slate-500">
              貼上 JSON 陣列（欄位包含 <code className="text-slate-700">company</code>、<code className="text-slate-700">title</code>、<code className="text-slate-700">value</code> 1–5、<code className="text-slate-700">impact</code>、<code className="text-slate-700">categories</code>、<code className="text-slate-700">skills</code>、<code className="text-slate-700">senior_story</code>、<code className="text-slate-700">story</code>），系統會依公司與標題自動 upsert。
            </p>
            <form onSubmit={handleImport} className="space-y-3">
              <textarea
                rows={8}
                required
                value={importText}
                onChange={(e) => setImportText(e.target.value)}
                placeholder='[{"company": "Synology", "value": 5, "title": "...", "impact": "..."}]'
                className="w-full rounded-lg border border-slate-200 p-3 text-xs font-mono focus:outline-none focus:ring-2 focus:ring-brand-300"
              />
              <div className="flex justify-end gap-2">
                <Button variant="secondary" size="sm" type="button" onClick={() => setImportOpen(false)}>
                  取消
                </Button>
                <Button variant="primary" size="sm" type="submit" loading={importing}>
                  開始匯入
                </Button>
              </div>
            </form>
          </Card>
        </div>
      )}
    </div>
  )
}
