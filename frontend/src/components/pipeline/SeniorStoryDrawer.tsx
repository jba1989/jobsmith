import { useEffect, useRef, useState } from "react"
import { createPortal } from "react-dom"
import type { Contribution } from "../../types"
import { Badge } from "../../ui/Badge"
import { BookOpen, ExternalLink, X } from "../../ui/icons"

const DRAWER_WIDTH_KEY = "jobsmith.seniorStoryDrawer.width"
const DEFAULT_WIDTH = 608
const MIN_WIDTH = 360

function clampDrawerWidth(width: number): number {
  const maxW = typeof window !== "undefined" ? Math.max(480, Math.floor(window.innerWidth * 0.92)) : 1200
  return Math.min(maxW, Math.max(MIN_WIDTH, Math.round(width)))
}

function loadSavedWidth(): number {
  try {
    const raw = localStorage.getItem(DRAWER_WIDTH_KEY)
    const parsed = raw ? Number(raw) : NaN
    return Number.isFinite(parsed) && parsed > 0 ? clampDrawerWidth(parsed) : DEFAULT_WIDTH
  } catch {
    return DEFAULT_WIDTH
  }
}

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

export function SeniorStoryDrawer(
  {
    item,
    allContributions,
    onSelect,
    onClose,
  }: {
    item: Contribution | null
    allContributions: Contribution[]
    onSelect: (c: Contribution) => void
    onClose: () => void
  },
) {
  const [width, setWidth] = useState<number>(() => loadSavedWidth())
  const [isResizing, setIsResizing] = useState(false)
  const widthRef = useRef(width)
  widthRef.current = width

  useEffect(() => {
    if (!item) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose()
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [item, onClose])

  function startResize(e: React.PointerEvent<HTMLDivElement>) {
    e.preventDefault()
    e.stopPropagation()
    setIsResizing(true)
    const prevUserSelect = document.body.style.userSelect
    const prevCursor = document.body.style.cursor
    document.body.style.userSelect = "none"
    document.body.style.cursor = "col-resize"

    const onMove = (ev: PointerEvent) => {
      const next = clampDrawerWidth(window.innerWidth - ev.clientX)
      widthRef.current = next
      setWidth(next)
    }
    const onUp = () => {
      document.body.style.userSelect = prevUserSelect
      document.body.style.cursor = prevCursor
      setIsResizing(false)
      try {
        localStorage.setItem(DRAWER_WIDTH_KEY, String(widthRef.current))
      } catch { /* ignore storage errors */ }
      window.removeEventListener("pointermove", onMove)
      window.removeEventListener("pointerup", onUp)
      window.removeEventListener("pointercancel", onUp)
    }

    window.addEventListener("pointermove", onMove)
    window.addEventListener("pointerup", onUp)
    window.addEventListener("pointercancel", onUp)
  }

  function resetWidth() {
    const next = clampDrawerWidth(DEFAULT_WIDTH)
    setWidth(next)
    try {
      localStorage.setItem(DRAWER_WIDTH_KEY, String(next))
    } catch { /* ignore */ }
  }

  if (!item) return null

  const related = allContributions
    .filter((c) => c.id !== item.id && c.company === item.company && (c.senior_story || c.story))
    .sort((a, b) => b.value - a.value)
    .slice(0, 4)

  return createPortal(
    <div
      className="no-print fixed inset-0 z-50 flex justify-end bg-slate-900/35 backdrop-blur-[1px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Senior 面試素材"
    >
      <aside
        style={{ width: `${width}px` }}
        className={`relative max-w-[100vw] sm:max-w-[92vw] h-full bg-white shadow-2xl border-l border-slate-200 flex flex-col overflow-hidden ${
          isResizing ? "select-none" : ""
        }`}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Left-edge Resize Handle (Desktop) */}
        <div
          role="separator"
          aria-orientation="vertical"
          aria-label="拖曳調整側邊欄寬度（雙擊重設）"
          title="拖曳調整寬度（雙擊重設預設寬度）"
          onPointerDown={startResize}
          onDoubleClick={resetWidth}
          className="hidden sm:flex items-center justify-center absolute left-0 top-0 bottom-0 w-2.5 -ml-1 cursor-col-resize group z-20"
        >
          <span
            className={`w-1 h-12 rounded-full transition ${
              isResizing ? "bg-brand-600" : "bg-slate-300/70 group-hover:bg-brand-500"
            }`}
          />
        </div>
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between gap-3 bg-slate-50/70">
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="w-9 h-9 rounded-lg bg-brand-100 text-brand-700 flex items-center justify-center shrink-0">
              <BookOpen className="w-4 h-4" />
            </span>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-base font-bold text-slate-900">Senior 面試素材</span>
                {item.senior_story && <Badge tone="brand">📖 Senior 故事</Badge>}
              </div>
              <p className="text-xs sm:text-sm text-slate-500 truncate">
                {item.company}
                {item.project ? ` · ${item.project}` : ""}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="關閉面試素材"
            className="p-2 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-200/60 transition shrink-0"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-5 scrollbar-slim">
          {/* Contribution Header Card */}
          <div className="flex items-start gap-4">
            <div className="shrink-0 flex flex-col items-center">
              <div
                className={`w-12 h-12 rounded-xl flex flex-col items-center justify-center font-bold ${valueBadgeClass(
                  item.value,
                )}`}
              >
                <span className="text-base leading-none tabular-nums">{item.value}</span>
                <span className="text-xs leading-none opacity-80 mt-0.5">★</span>
              </div>
              <span className="text-xs text-slate-500 mt-1 whitespace-nowrap">
                {VALUE_LABELS[item.value] || ""}
              </span>
            </div>

            <div className="flex-1 min-w-0 space-y-2">
              <div className="flex items-start justify-between gap-2">
                <h3 className="text-base font-bold text-slate-900 leading-snug">{item.title}</h3>
                {item.issue_url && (
                  <a
                    href={item.issue_url}
                    target="_blank"
                    rel="noreferrer"
                    className="p-1 rounded-md text-slate-400 hover:text-brand-600 hover:bg-brand-50 transition shrink-0"
                    title="開啟原始連結"
                  >
                    <ExternalLink className="w-4 h-4" />
                  </a>
                )}
              </div>

              {item.impact && (
                <p className="text-sm text-slate-600 leading-relaxed">
                  <strong className="text-slate-800 font-medium">Impact：</strong>
                  {item.impact}
                </p>
              )}

              <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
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
            </div>
          </div>

          {/* Senior Narrative Section */}
          {item.story ? (
            <div className="rounded-xl border border-brand-200 bg-brand-50/50 p-4 sm:p-5 space-y-4 text-sm">
              {item.story.summary && (
                <div>
                  <div className="font-semibold text-brand-700 mb-1.5">30–60 秒口頭敘事</div>
                  <p className="text-slate-800 leading-relaxed whitespace-pre-line">
                    {item.story.summary}
                  </p>
                </div>
              )}

              {item.story.hooks.length > 0 && (
                <div>
                  <div className="font-semibold text-brand-700 mb-1.5">刻意留下的面試鉤子</div>
                  <ul className="list-disc pl-5 space-y-1.5 text-slate-700">
                    {item.story.hooks.map((hook, idx) => (
                      <li key={idx}>{hook}</li>
                    ))}
                  </ul>
                </div>
              )}

              {item.story.qa && (
                <div>
                  <div className="font-semibold text-brand-700 mb-1.5">追問準備</div>
                  <p className="text-slate-700 leading-relaxed whitespace-pre-line">
                    {item.story.qa}
                  </p>
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 p-4 text-sm text-slate-500">
              此筆工作貢獻尚未填寫 Senior 口頭敘事內容，可至左側選單「工作貢獻」編輯補充。
            </div>
          )}

          {/* Related Senior Stories */}
          {related.length > 0 && (
            <div className="pt-3 border-t border-slate-200 space-y-2.5">
              <div className="text-xs font-semibold text-slate-500">
                {item.company} 其他高價值故事
              </div>
              <div className="space-y-2">
                {related.map((rel) => (
                  <button
                    key={rel.id}
                    type="button"
                    onClick={() => onSelect(rel)}
                    className="w-full text-left rounded-lg border border-slate-200 px-3.5 py-2.5 hover:border-brand-300 hover:bg-brand-50/40 transition flex items-center justify-between gap-2"
                  >
                    <span className="text-sm font-medium text-slate-800 truncate">{rel.title}</span>
                    <span className="text-xs font-semibold text-brand-600 shrink-0 tabular-nums">
                      {rel.value}★
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </aside>
    </div>,
    document.body,
  )
}
