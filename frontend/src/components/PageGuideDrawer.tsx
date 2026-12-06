import { useEffect, useRef, useState } from "react"
import { createPortal } from "react-dom"
import type { AiPromptSpec, FlowNodeKind } from "../lib/pageGuides"
import { getPageGuide } from "../lib/pageGuides"
import type { Tab } from "../lib/router"
import { Badge } from "../ui/Badge"
import {
  ArrowDown,
  ArrowRight,
  Bot,
  BookOpen,
  Database,
  GitBranch,
  HelpCircle,
  ListChecks,
  X,
} from "../ui/icons"

const DRAWER_WIDTH_KEY = "jobsmith.pageGuideDrawer.width"
const DEFAULT_RATIO = 0.8
const MIN_WIDTH = 380

type SectionTab = "all" | "steps" | "flow" | "ai" | "rules"

function defaultDrawerWidth(): number {
  if (typeof window === "undefined") return 1024
  return Math.round(window.innerWidth * DEFAULT_RATIO)
}

function clampDrawerWidth(width: number): number {
  if (typeof window === "undefined") return Math.max(MIN_WIDTH, Math.round(width))
  const maxW = Math.max(480, Math.floor(window.innerWidth * 0.96))
  const minW = Math.min(MIN_WIDTH, maxW)
  return Math.min(maxW, Math.max(minW, Math.round(width)))
}

function loadSavedWidth(): number {
  const fallback = clampDrawerWidth(defaultDrawerWidth())
  try {
    const raw = localStorage.getItem(DRAWER_WIDTH_KEY)
    const parsed = raw ? Number(raw) : NaN
    return Number.isFinite(parsed) && parsed > 0 ? clampDrawerWidth(parsed) : fallback
  } catch {
    return fallback
  }
}

/** 將 `**重點文字**` 安全轉為粗體節點，不依賴任何 HTML 注入。 */
function renderRichText(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g)
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-slate-900">
          {part.slice(2, -2)}
        </strong>
      )
    }
    return <span key={idx}>{part}</span>
  })
}

const FLOW_KIND_META: Record<
  FlowNodeKind,
  { label: string; tone: "brand" | "amber" | "slate" | "emerald" }
> = {
  branch: { label: "模式分流", tone: "amber" },
  decision: { label: "核心判斷", tone: "brand" },
  process: { label: "處理步驟", tone: "slate" },
  output: { label: "產出與存檔", tone: "emerald" },
}

const TIER_TONES: Record<AiPromptSpec["tierLabel"], "brand" | "emerald" | "amber" | "slate"> = {
  輕量模型: "slate",
  標準模型: "emerald",
  高階審查模型: "brand",
  規則篩選: "amber",
}

const SECTION_TABS: { id: SectionTab; label: string }[] = [
  { id: "all", label: "全部重點" },
  { id: "steps", label: "怎麼操作" },
  { id: "flow", label: "程式判斷流程" },
  { id: "ai", label: "AI 提示詞與依據" },
  { id: "rules", label: "重點數字與存檔" },
]

export function PageGuideDrawer(
  {
    open,
    tab,
    onClose,
    onNavigate,
  }: {
    open: boolean
    tab: Tab
    onClose: () => void
    onNavigate: (nextTab: Tab) => void
  },
) {
  const [width, setWidth] = useState<number>(() => loadSavedWidth())
  const [isResizing, setIsResizing] = useState(false)
  const [section, setSection] = useState<SectionTab>("all")
  const [focusedStep, setFocusedStep] = useState<{ tab: Tab; index: number }>({
    tab,
    index: 0,
  })
  const widthRef = useRef(width)

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose()
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [open, onClose])

  useEffect(() => {
    const onWindowResize = () => {
      setWidth((w) => clampDrawerWidth(w))
    }
    window.addEventListener("resize", onWindowResize)
    return () => window.removeEventListener("resize", onWindowResize)
  }, [])

  function startResize(e: React.PointerEvent<HTMLDivElement>) {
    e.preventDefault()
    e.stopPropagation()
    widthRef.current = width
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
      } catch {
        /* ignore storage errors */
      }
      window.removeEventListener("pointermove", onMove)
      window.removeEventListener("pointerup", onUp)
      window.removeEventListener("pointercancel", onUp)
    }

    window.addEventListener("pointermove", onMove)
    window.addEventListener("pointerup", onUp)
    window.addEventListener("pointercancel", onUp)
  }

  function resetToDefaultWidth() {
    const next = clampDrawerWidth(defaultDrawerWidth())
    setWidth(next)
    try {
      localStorage.setItem(DRAWER_WIDTH_KEY, String(next))
    } catch {
      /* ignore */
    }
  }

  if (!open) return null

  const guide = getPageGuide(tab)
  const activeNodeIdx = focusedStep.tab === tab ? focusedStep.index : 0
  const widthPct =
    typeof window !== "undefined" && window.innerWidth > 0
      ? Math.round((width / window.innerWidth) * 100)
      : 80

  const showSteps = section === "all" || section === "steps"
  const showFlow = section === "all" || section === "flow"
  const showAi = section === "all" || section === "ai"
  const showRules = section === "all" || section === "rules"

  return createPortal(
    <div
      className="no-print fixed inset-0 z-50 flex justify-end bg-slate-900/35 backdrop-blur-[1px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={`${guide.title} 功能說明與程式邏輯`}
    >
      <aside
        style={{ width: `${width}px` }}
        className={`relative max-w-[100vw] sm:max-w-[96vw] h-full bg-white shadow-2xl border-l border-slate-200 flex flex-col overflow-hidden ${
          isResizing ? "select-none" : ""
        }`}
        onClick={(e) => e.stopPropagation()}
      >
        {/* 左側拖曳調整寬度把手 */}
        <div
          role="separator"
          aria-orientation="vertical"
          aria-label="拖曳調整說明抽屜寬度（雙擊重設為 80%）"
          title="拖曳調整寬度（雙擊重設為 80% 螢幕寬度）"
          onPointerDown={startResize}
          onDoubleClick={resetToDefaultWidth}
          className="hidden sm:flex items-center justify-center absolute left-0 top-0 bottom-0 w-3 -ml-1.5 cursor-col-resize group z-20"
        >
          <span
            className={`w-1 h-14 rounded-full transition ${
              isResizing ? "bg-brand-600" : "bg-slate-300/80 group-hover:bg-brand-500"
            }`}
          />
        </div>

        {/* Header */}
        <div className="px-5 sm:px-6 py-4 border-b border-slate-200 bg-slate-50/80 flex items-start justify-between gap-4 shrink-0">
          <div className="flex items-start gap-3 min-w-0">
            <span className="w-10 h-10 rounded-xl bg-brand-100 text-brand-700 flex items-center justify-center shrink-0 mt-0.5">
              <HelpCircle className="w-5 h-5" />
            </span>
            <div className="min-w-0 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="brand">{guide.category}</Badge>
                <span className="hidden sm:inline-flex items-center gap-1.5 text-xs text-slate-400">
                  <span>左緣可拖曳調寬（目前 {widthPct}%）</span>
                  {widthPct !== 80 && (
                    <button
                      type="button"
                      onClick={resetToDefaultWidth}
                      className="text-brand-600 hover:text-brand-700 underline font-medium"
                    >
                      重設 80%
                    </button>
                  )}
                </span>
              </div>
              <h2 className="text-base sm:text-lg font-bold text-slate-900">
                {guide.title}
              </h2>
              <p className="text-xs sm:text-sm text-slate-600">{renderRichText(guide.summary)}</p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="關閉本頁說明"
            title="關閉 (Esc)"
            className="p-2 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 transition shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Section Tabs */}
        <div className="px-5 sm:px-6 pt-2 border-b border-slate-200 bg-white flex items-center gap-1 overflow-x-auto whitespace-nowrap shrink-0">
          {SECTION_TABS.map((t) => {
            const active = section === t.id
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setSection(t.id)}
                className={`px-3 py-2 text-xs sm:text-sm font-medium border-b-2 transition ${
                  active
                    ? "border-brand-600 text-brand-700"
                    : "border-transparent text-slate-500 hover:text-slate-800"
                }`}
              >
                {t.label}
              </button>
            )
          })}
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-5 sm:px-6 py-5 space-y-6 bg-slate-50/40">
          {/* Why it matters */}
          <div className="rounded-xl border border-brand-100 bg-brand-50/50 p-4 flex items-start gap-3">
            <BookOpen className="w-5 h-5 text-brand-600 shrink-0 mt-0.5" />
            <div className="space-y-1 text-sm">
              <div className="font-semibold text-slate-900">什麼時候用這頁</div>
              <p className="text-slate-700 leading-relaxed">{renderRichText(guide.whenToUse)}</p>
            </div>
          </div>

          {/* 1. 操作步驟 */}
          {showSteps && (
            <section className="space-y-3">
              <div className="flex items-center gap-2">
                <ListChecks className="w-4 h-4 text-brand-600" />
                <h3 className="text-sm sm:text-base font-bold text-slate-900">怎麼操作</h3>
              </div>
              <ul className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                {guide.steps.map((step, i) => (
                  <li
                    key={step}
                    className="rounded-xl border border-slate-200 bg-white p-3.5 flex items-start gap-3 shadow-sm"
                  >
                    <span className="w-6 h-6 rounded-full bg-brand-600 text-white text-xs font-bold flex items-center justify-center shrink-0 mt-0.5">
                      {i + 1}
                    </span>
                    <span className="text-sm text-slate-700 leading-relaxed">
                      {renderRichText(step)}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {/* 2. 程式判斷流程圖 */}
          {showFlow && (
            <section className="space-y-3">
              <div className="flex items-center gap-2">
                <GitBranch className="w-4 h-4 text-brand-600" />
                <h3 className="text-sm sm:text-base font-bold text-slate-900">程式怎麼判斷</h3>
              </div>

              <div className="space-y-1.5">
                {guide.flow.map((item, i) => {
                  const meta = FLOW_KIND_META[item.kind]
                  const isFocused = i === activeNodeIdx
                  return (
                    <div key={item.node}>
                      <button
                        type="button"
                        onClick={() => setFocusedStep({ tab, index: i })}
                        className={`w-full text-left rounded-xl border p-4 transition ${
                          isFocused
                            ? "border-brand-400 bg-white ring-2 ring-brand-100 shadow-sm"
                            : "border-slate-200 bg-white hover:border-slate-300"
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                          <span className="font-semibold text-sm text-slate-900">
                            {item.node}
                          </span>
                          <Badge tone={meta.tone}>{meta.label}</Badge>
                        </div>
                        <ul className="space-y-1.5 list-disc pl-4 marker:text-brand-500 text-xs sm:text-sm text-slate-700 leading-relaxed">
                          {item.bullets.map((bullet) => (
                            <li key={bullet}>{renderRichText(bullet)}</li>
                          ))}
                        </ul>
                      </button>
                      {i < guide.flow.length - 1 && (
                        <div className="flex justify-center py-0.5 text-slate-400" aria-hidden>
                          <ArrowDown className="w-4 h-4" />
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            </section>
          )}

          {/* 3. AI 提示詞與 AI 判斷依據 */}
          {showAi && (
            <section className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Bot className="w-4 h-4 text-brand-600" />
                  <h3 className="text-sm sm:text-base font-bold text-slate-900">
                    給 AI 的提示詞與判斷依據
                  </h3>
                </div>
                <Badge tone={guide.aiUsage.usesAi ? "brand" : "slate"}>
                  {guide.aiUsage.usesAi ? "會呼叫 AI" : "不直接呼叫 AI"}
                </Badge>
              </div>

              <div className="text-xs sm:text-sm text-slate-700 bg-white border border-slate-200 rounded-xl p-3.5 leading-relaxed">
                {renderRichText(guide.aiUsage.summary)}
              </div>

              {guide.aiUsage.prompts.length > 0 && (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                  {guide.aiUsage.prompts.map((prompt) => (
                    <div
                      key={prompt.agentName}
                      className="rounded-xl border border-slate-200 bg-white p-4 space-y-3 shadow-sm"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-sm text-slate-900">
                          {prompt.agentName}
                        </span>
                        <Badge tone={TIER_TONES[prompt.tierLabel]}>{prompt.tierLabel}</Badge>
                      </div>
                      <div className="space-y-1.5">
                        <div className="text-xs font-semibold text-brand-700">提示詞重點</div>
                        <ul className="space-y-1 list-disc pl-4 marker:text-brand-500 text-xs sm:text-sm text-slate-700 leading-relaxed">
                          {prompt.promptBullets.map((b) => (
                            <li key={b}>{renderRichText(b)}</li>
                          ))}
                        </ul>
                      </div>
                      <div className="pt-2 border-t border-slate-100 space-y-1.5">
                        <div className="text-xs font-semibold text-slate-600">判斷依據與保底</div>
                        <ul className="space-y-1 list-disc pl-4 marker:text-slate-400 text-xs sm:text-sm text-slate-700 leading-relaxed">
                          {prompt.criteriaBullets.map((b) => (
                            <li key={b}>{renderRichText(b)}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}

          {/* 4. 重點數字與資料存檔 */}
          {showRules && (
            <section className="space-y-3">
              <div className="flex items-center gap-2">
                <Database className="w-4 h-4 text-brand-600" />
                <h3 className="text-sm sm:text-base font-bold text-slate-900">
                  重點數字與資料存檔
                </h3>
              </div>
              <ul className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {guide.rules.map((rule) => (
                  <li
                    key={rule.label}
                    className="rounded-xl border border-slate-200 bg-white p-3.5 space-y-1 shadow-sm"
                  >
                    <div className="text-xs font-semibold text-brand-700">{rule.label}</div>
                    <p className="text-xs sm:text-sm text-slate-700 leading-relaxed">
                      {renderRichText(rule.value)}
                    </p>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>

        {/* Footer: Related Pages Jump + Close */}
        <div className="px-5 sm:px-6 py-3 border-t border-slate-200 bg-slate-50/90 flex flex-wrap items-center justify-between gap-3 shrink-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-slate-500">接著可看：</span>
            {guide.relations.map((rel) => (
              <button
                key={rel.id}
                type="button"
                onClick={() => onNavigate(rel.id)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-700 hover:border-brand-300 hover:text-brand-700 transition focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300"
              >
                <span>{rel.label}</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={onClose}
            className="px-3.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-700 hover:bg-slate-100 transition focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300"
          >
            關閉說明 (Esc)
          </button>
        </div>
      </aside>
    </div>,
    document.body,
  )
}
