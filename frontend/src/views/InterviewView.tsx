import { useEffect, useRef, useState } from "react"
import type { MouseEvent } from "react"
import type {
  CandidateProfile,
  UserProfile,
  InterviewQuestion,
  AnswerFeedback,
  InterviewSummary,
  InterviewUsage,
  InterviewPromptSnapshot,
  InterviewJdCleanMeta,
  InterviewTurnRecord,
  InterviewSessionSummary,
  InterviewSessionDetail,
  Seed,
} from "../types"
import { profileDisplayName } from "../lib/profiles"
import { newTaskId, stopTask } from "../lib/taskControl"
import { Card } from "../ui/Card"
import { Button } from "../ui/Button"
import { Badge } from "../ui/Badge"
import { EmptyState } from "../ui/EmptyState"
import { ScoreRing } from "../components/ScoreRing"
import {
  MessagesSquare, CheckCircle2, AlertTriangle, RefreshCw, ArrowRight, Archive, Loader2, X,
  UserRound, XCircle, Trophy, Gauge, Sparkles, Cpu, Coins, Timer, ClipboardList, Trash2,
  ChevronDown, ChevronUp, FileText, Wand2,
} from "../ui/icons"

interface PkgPick {
  id: number; job_title: string; company: string; match_score: number; status?: string
}

// 每個職缺／每場練習一個獨立的面試對話 session，並與後端 interview_sessions 即時同步存檔。
interface Session {
  key: string
  sessionId: number | null
  title: string
  jd: string
  compactJd: string
  jdCleanMeta: InterviewJdCleanMeta | null
  profile: UserProfile | null
  loading: boolean   // 出題／載入紀錄中
  busy: boolean      // 送出/評分/總評中
  error: string
  questions: InterviewQuestion[]
  idx: number
  answer: string
  feedback: AnswerFeedback | null
  turns: InterviewTurnRecord[]
  summary: InterviewSummary | null
  startUsage: InterviewUsage | null
  summaryUsage: InterviewUsage | null
  totalInputTokens: number
  totalOutputTokens: number
  totalUncachedInputTokens: number
  totalCacheReadTokens: number
  totalCostUsd: number
}

function newSession(key: string, title: string, jd = "", profile: UserProfile | null = null): Session {
  return {
    key,
    sessionId: null,
    title,
    jd,
    compactJd: "",
    jdCleanMeta: null,
    profile,
    loading: true,
    busy: false,
    error: "",
    questions: [],
    idx: 0,
    answer: "",
    feedback: null,
    turns: [],
    summary: null,
    startUsage: null,
    summaryUsage: null,
    totalInputTokens: 0,
    totalOutputTokens: 0,
    totalUncachedInputTokens: 0,
    totalCacheReadTokens: 0,
    totalCostUsd: 0,
  }
}

const jdTitle = (jd: string) =>
  jd.split("\n").map((s) => s.trim()).find(Boolean)?.slice(0, 32) || "面試練習"

function fmtNum(n: number | undefined | null): string {
  return Number(n || 0).toLocaleString("en-US")
}

function fmtDate(iso: string): string {
  try {
    return new Date(iso).toLocaleString("zh-TW", { dateStyle: "medium", timeStyle: "short" })
  } catch {
    return iso
  }
}

function fmtDuration(ms?: number): string {
  if (!ms || ms <= 0) return ""
  const s = Math.max(1, Math.round(ms / 1000))
  if (s < 60) return `${s} 秒`
  const m = Math.floor(s / 60)
  const rem = s % 60
  return rem ? `${m} 分 ${rem} 秒` : `${m} 分`
}

function fmtCost(usd?: number): string {
  if (!usd || usd <= 0) return ""
  return usd < 0.01 ? `$${usd.toFixed(4)}` : `$${usd.toFixed(3)}`
}

function UsageInline({ usage, prefix }: { usage?: InterviewUsage | null; prefix?: string }) {
  if (!usage) return null
  const inTok = usage.input_tokens || 0
  const outTok = usage.output_tokens || 0
  const cacheRead = usage.cache_read_tokens || 0
  const cacheCreate = usage.cache_creation_tokens || 0
  const uncached = usage.uncached_input_tokens !== undefined
    ? usage.uncached_input_tokens
    : Math.max(0, inTok - cacheRead - cacheCreate)
  const thinking = usage.thinking_tokens || 0
  const dur = fmtDuration(usage.latency_ms)
  const cost = fmtCost(usage.cost_usd)
  const hasCache = cacheRead > 0 || cacheCreate > 0

  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
      {prefix && <span className="font-medium text-slate-500">{prefix}</span>}
      {hasCache ? (
        <>
          <span
            className="inline-flex items-center gap-1 rounded-md bg-emerald-50 border border-emerald-200 px-2 py-0.5 font-mono text-emerald-800"
            title="本次實際新計算的未快取輸入 Token（不含 CLI Agent 固定底座快取）"
          >
            <Cpu className="w-3 h-3 text-emerald-600" />
            新輸入 {fmtNum(uncached)}
          </span>
          <span
            className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-0.5 font-mono text-slate-600"
            title={`CLI 底座／上下文快取讀取 ${fmtNum(cacheRead)}${cacheCreate > 0 ? ` + 建立快取 ${fmtNum(cacheCreate)}` : ""}（總 Input ${fmtNum(inTok)}）`}
          >
            快取讀取 {fmtNum(cacheRead)}
          </span>
        </>
      ) : (
        <span className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-0.5 font-mono text-slate-700">
          <Cpu className="w-3 h-3 text-brand-600" />
          Input {fmtNum(inTok)}
        </span>
      )}
      <span
        className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-0.5 font-mono text-slate-700"
        title={thinking > 0 ? `回覆輸出 ${fmtNum(Math.max(0, outTok - thinking))} + 推理思考 ${fmtNum(thinking)}` : undefined}
      >
        Output {fmtNum(outTok)}{thinking > 0 ? ` (含思考 ${fmtNum(thinking)})` : ""}
      </span>
      {cost && (
        <span className="inline-flex items-center gap-1 rounded-md bg-amber-50 px-2 py-0.5 font-mono text-amber-800">
          <Coins className="w-3 h-3 text-amber-600" />{cost}
        </span>
      )}
      {usage.harness_mode === "pure_llm" && (
        <span
          className="inline-flex items-center gap-1 rounded-md bg-teal-50 border border-teal-200 px-2 py-0.5 text-[11px] font-medium text-teal-800"
          title="已透過 jobsmith-pure-llm 自訂 Agent 卸除全域 MCP Tools、80+ Skills、Plugins 與預設 Coding 工具描述"
        >
          0 MCP / 0 工具模式
        </span>
      )}
      {dur && (
        <span className="inline-flex items-center gap-1 text-slate-400">
          <Timer className="w-3 h-3" />{dur}
        </span>
      )}
    </div>
  )
}

function PromptInspector({ snapshot }: { snapshot?: InterviewPromptSnapshot | null }) {
  const [open, setOpen] = useState(false)
  if (!snapshot) return null
  const jdSaved = snapshot.jd_original_chars > snapshot.jd_sent_chars
    ? Math.round((1 - snapshot.jd_sent_chars / Math.max(1, snapshot.jd_original_chars)) * 100)
    : 0
  return (
    <div className="mt-3 rounded-lg border border-slate-200 bg-white overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full px-3 py-2 text-left flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600 hover:bg-slate-50 transition"
      >
        <span className="inline-flex items-center gap-1.5 font-medium text-slate-700">
          <FileText className="w-3.5 h-3.5 text-brand-600" />
          觀測面板：檢視本次送給 AI 的實際業務 Prompt（共 {fmtNum(snapshot.total_prompt_chars)} 字元）
        </span>
        <span className="inline-flex items-center gap-2 font-mono text-[11px] text-slate-500">
          <span>
            JD {fmtNum(snapshot.jd_sent_chars)} 字{jdSaved > 0 ? ` (-${jdSaved}%)` : ""}
          </span>
          <span>· 精選經歷 {fmtNum(snapshot.context_chars)} 字</span>
          <span>· 規則+Schema {fmtNum(snapshot.system_chars + snapshot.schema_chars)} 字</span>
          {open ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
        </span>
      </button>
      {open && (
        <div className="border-t border-slate-200 bg-slate-50 p-3 space-y-2.5 text-xs">
          <div className="flex flex-wrap gap-2 font-mono text-[11px] text-slate-600">
            <span className="rounded bg-white border border-slate-200 px-2 py-0.5">
              教練指令：{fmtNum(snapshot.system_chars)} 字
            </span>
            <span className="rounded bg-white border border-slate-200 px-2 py-0.5">
              核心 JD：{fmtNum(snapshot.jd_original_chars)} → {fmtNum(snapshot.jd_sent_chars)} 字
            </span>
            <span className="rounded bg-white border border-slate-200 px-2 py-0.5">
              履歷原文：{fmtNum(snapshot.profile_raw_chars)} 字（0 傳送）→ 精選經歷：{fmtNum(snapshot.context_chars)} 字
            </span>
            <span className="rounded bg-white border border-slate-200 px-2 py-0.5">
              題目+回答：{fmtNum(snapshot.question_answer_chars)} 字
            </span>
            <span className="rounded bg-white border border-slate-200 px-2 py-0.5">
              JSON Schema：{fmtNum(snapshot.schema_chars)} 字
            </span>
          </div>
          <div>
            <p className="font-semibold text-slate-700 mb-1">實際送出的業務資料（Human Prompt，含清洗後 JD 與入選的 Top 4 經歷）</p>
            <pre className="max-h-72 overflow-auto whitespace-pre-wrap rounded border border-slate-200 bg-white p-2.5 font-mono text-[11px] text-slate-700 leading-relaxed">
              {snapshot.human_prompt}
            </pre>
          </div>
          <details className="text-slate-600">
            <summary className="cursor-pointer font-medium hover:text-slate-800">展開教練系統規則（System Prompt）</summary>
            <pre className="mt-1.5 max-h-56 overflow-auto whitespace-pre-wrap rounded border border-slate-200 bg-white p-2.5 font-mono text-[11px] text-slate-600 leading-relaxed">
              {snapshot.system_prompt}
            </pre>
          </details>
        </div>
      )}
    </div>
  )
}

function SessionTokenBar({ session }: { session: Session }) {
  const [showJdDiff, setShowJdDiff] = useState(false)
  const cost = fmtCost(session.totalCostUsd)
  const hasCache = session.totalCacheReadTokens > 0
  const meta = session.jdCleanMeta
  const modeText = meta?.mode === "llm_cheap"
    ? "輕量模型 + low effort 清洗"
    : meta?.mode === "cached"
      ? "快取核心 JD"
      : "規則清洗福利雜訊"

  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50/80 px-3.5 py-2.5 space-y-2 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 text-slate-700">
          <span className="inline-flex items-center gap-1 font-medium text-slate-700">
            <Cpu className="w-3.5 h-3.5 text-brand-600" />
            本場累計 Token：
          </span>
          {hasCache ? (
            <>
              <span
                className="rounded-md bg-emerald-50 border border-emerald-200 px-2 py-0.5 font-mono text-emerald-900"
                title="實際新輸入的業務與對話 Token 累計（不含固定底座快取）"
              >
                新輸入 <strong className="font-semibold">{fmtNum(session.totalUncachedInputTokens)}</strong>
              </span>
              <span
                className="rounded-md bg-white border border-slate-200 px-2 py-0.5 font-mono text-slate-600"
                title={`命中快取的 CLI 底座 Token 累計（總 Input 為 ${fmtNum(session.totalInputTokens)}）`}
              >
                快取讀取 <strong>{fmtNum(session.totalCacheReadTokens)}</strong>
              </span>
            </>
          ) : (
            <span className="rounded-md bg-white border border-slate-200 px-2 py-0.5 font-mono">
              Input <strong className="text-slate-900">{fmtNum(session.totalInputTokens)}</strong>
            </span>
          )}
          <span className="rounded-md bg-white border border-slate-200 px-2 py-0.5 font-mono">
            Output <strong className="text-slate-900">{fmtNum(session.totalOutputTokens)}</strong>
          </span>
          {cost && (
            <span className="inline-flex items-center gap-1 rounded-md bg-amber-50 border border-amber-200 px-2 py-0.5 font-mono text-amber-800">
              <Coins className="w-3 h-3 text-amber-600" />{cost}
            </span>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2 text-slate-500">
          {meta && meta.original_chars > 0 && (
            <button
              type="button"
              onClick={() => setShowJdDiff((v) => !v)}
              className="inline-flex items-center gap-1 rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-indigo-800 hover:bg-indigo-100 transition"
              title="點擊檢視清洗前後的職缺內容對照，確認核心技術要求未遺漏"
            >
              <Wand2 className="w-3 h-3 text-indigo-600" />
              JD 核心提煉：{fmtNum(meta.original_chars)} → {fmtNum(meta.cleaned_chars)} 字
              {meta.saved_pct > 0 ? ` (-${meta.saved_pct}%)` : ""}
            </button>
          )}
          <span>已作答 {session.turns.length} / {session.questions.length} 題</span>
          {session.sessionId && (
            <span className="inline-flex items-center gap-1 text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-full px-2 py-0.5">
              <CheckCircle2 className="w-3 h-3" />自動存檔 #{session.sessionId}
            </span>
          )}
        </div>
      </div>

      {showJdDiff && session.compactJd && (
        <div className="rounded-lg border border-indigo-200 bg-white p-3 space-y-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
            <span className="font-semibold text-indigo-900">
              送入面試官的核心職缺內容（{modeText}；已剔除勞健保／禮券／宣傳雜訊）
            </span>
            {meta?.clean_usage && (meta.clean_usage.input_tokens > 0 || meta.clean_usage.output_tokens > 0) && (
              <span className="font-mono">
                一次性清洗消耗：新輸入 {fmtNum(meta.clean_usage.uncached_input_tokens ?? meta.clean_usage.input_tokens)} · Out {fmtNum(meta.clean_usage.output_tokens)}
              </span>
            )}
          </div>
          <pre className="max-h-52 overflow-auto whitespace-pre-wrap rounded border border-slate-200 bg-slate-50 p-2.5 font-mono text-[11px] text-slate-700 leading-relaxed">
            {session.compactJd}
          </pre>
        </div>
      )}
    </div>
  )
}

function TurnHistoryList(
  {
    turns,
    startUsage,
    summaryUsage,
    defaultExpandedAll = false,
    onJumpToQuestion,
  }: {
    turns: InterviewTurnRecord[]
    startUsage?: InterviewUsage | null
    summaryUsage?: InterviewUsage | null
    defaultExpandedAll?: boolean
    onJumpToQuestion?: (qIdx: number) => void
  },
) {
  const [expanded, setExpanded] = useState<Record<number, boolean>>({})
  if (!turns.length) return null

  const isOpen = (qIdx: number) =>
    expanded[qIdx] !== undefined ? expanded[qIdx] : defaultExpandedAll

  const toggle = (qIdx: number) =>
    setExpanded((prev) => ({ ...prev, [qIdx]: !isOpen(qIdx) }))

  return (
    <Card className="p-5 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold text-sm text-slate-800 flex items-center gap-1.5">
          <ClipboardList className="w-4 h-4 text-brand-600" />
          已練習問答與 Token 明細（{turns.length} 題）
        </h3>
        <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-400 font-mono">
          {startUsage && (startUsage.input_tokens > 0 || startUsage.output_tokens > 0) && (
            <span>出題 In {fmtNum(startUsage.input_tokens)} / Out {fmtNum(startUsage.output_tokens)}</span>
          )}
          {summaryUsage && (summaryUsage.input_tokens > 0 || summaryUsage.output_tokens > 0) && (
            <span>總評 In {fmtNum(summaryUsage.input_tokens)} / Out {fmtNum(summaryUsage.output_tokens)}</span>
          )}
        </div>
      </div>

      <div className="space-y-2.5">
        {turns.map((turn) => {
          const open = isOpen(turn.question_index)
          const u = turn.cumulative_usage || turn.usage
          const fb = turn.feedback
          return (
            <div key={turn.question_index} className="rounded-lg border border-slate-200 bg-white overflow-hidden">
              <button
                type="button"
                onClick={() => toggle(turn.question_index)}
                className="w-full px-3.5 py-3 text-left flex items-start gap-3 hover:bg-slate-50/80 transition focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300"
              >
                <div className={`shrink-0 w-9 h-9 rounded-lg grid place-items-center font-bold text-white text-xs ${
                  turn.score >= 80 ? "bg-emerald-600" : turn.score >= 60 ? "bg-amber-500" : "bg-slate-400"
                }`}>
                  {turn.score}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                    <span className="text-xs font-medium text-slate-500">第 {turn.question_index + 1} 題</span>
                    {turn.category && <Badge tone="brand">{turn.category}</Badge>}
                    {turn.attempts && turn.attempts > 1 && (
                      <span className="text-[11px] text-slate-400">（作答 {turn.attempts} 次）</span>
                    )}
                    {u && (
                      <span className="ml-auto font-mono text-[11px] text-slate-500 bg-slate-100 rounded px-1.5 py-0.5">
                        {(u.cache_read_tokens || 0) > 0
                          ? `新In ${fmtNum(u.uncached_input_tokens ?? Math.max(0, u.input_tokens - (u.cache_read_tokens || 0)))} · 快取 ${fmtNum(u.cache_read_tokens)} · Out ${fmtNum(u.output_tokens)}`
                          : `In ${fmtNum(u.input_tokens)} · Out ${fmtNum(u.output_tokens)}`}
                      </span>
                    )}
                  </div>
                  <p className="text-sm font-medium text-slate-800 line-clamp-2">{turn.question}</p>
                </div>
                <span className="text-slate-400 mt-1 shrink-0">
                  {open ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                </span>
              </button>

              {open && (
                <div className="px-4 pb-4 pt-2 border-t border-slate-100 bg-slate-50/40 space-y-3 text-sm">
                  <UsageInline usage={turn.usage} prefix="本次問答 Token：" />
                  {turn.attempts && turn.attempts > 1 && turn.cumulative_usage && (
                    <UsageInline usage={turn.cumulative_usage} prefix={`此題累計（${turn.attempts} 次）：`} />
                  )}

                  <div>
                    <p className="text-xs font-semibold text-slate-500 mb-1">你的回答</p>
                    <p className="whitespace-pre-wrap rounded-lg border border-slate-200 bg-white p-3 text-slate-700 leading-relaxed">
                      {turn.answer}
                    </p>
                  </div>

                  {fb?.strengths?.length > 0 && (
                    <div>
                      <p className="text-xs font-semibold text-emerald-700 mb-1">做得好</p>
                      <ul className="list-disc pl-5 space-y-1 text-slate-700">
                        {fb.strengths.map((s, i) => <li key={i}>{s}</li>)}
                      </ul>
                    </div>
                  )}

                  {fb?.matched_experiences && fb.matched_experiences.length > 0 && (
                    <div className="rounded-lg border border-brand-200 bg-brand-50/50 p-3">
                      <p className="text-xs font-semibold text-brand-800 mb-1 flex items-center gap-1">
                        <Trophy className="w-3.5 h-3.5 text-brand-600" />可套用的履歷高價值經歷
                      </p>
                      <ul className="list-disc pl-5 space-y-1 text-slate-700">
                        {fb.matched_experiences.map((m, i) => <li key={i}>{m}</li>)}
                      </ul>
                    </div>
                  )}

                  {fb?.improvements?.length > 0 && (
                    <div>
                      <p className="text-xs font-semibold text-amber-700 mb-1">具體調整建議</p>
                      <ul className="list-disc pl-5 space-y-1 text-slate-700">
                        {fb.improvements.map((s, i) => <li key={i}>{s}</li>)}
                      </ul>
                    </div>
                  )}

                  {fb?.quantification_guide && (
                    <div className="rounded-lg border border-indigo-200 bg-indigo-50/50 p-3">
                      <p className="text-xs font-semibold text-indigo-800 mb-1 flex items-center gap-1">
                        <Gauge className="w-3.5 h-3.5 text-indigo-600" />量化數據與評估指南
                      </p>
                      <p className="whitespace-pre-wrap leading-relaxed text-slate-700">{fb.quantification_guide}</p>
                    </div>
                  )}

                  {fb?.sample_answer && (
                    <div>
                      <p className="text-xs font-semibold text-slate-700 mb-1 flex items-center gap-1">
                        <Sparkles className="w-3.5 h-3.5 text-brand-600" />STAR 改寫示範答法
                      </p>
                      <p className="whitespace-pre-wrap leading-relaxed text-slate-700 bg-white border border-slate-200 rounded-lg p-3">
                        {fb.sample_answer}
                      </p>
                    </div>
                  )}

                  <PromptInspector snapshot={turn.prompt_snapshot || fb?.prompt_snapshot} />

                  {onJumpToQuestion && (
                    <div className="pt-1">
                      <Button variant="secondary" size="sm" onClick={() => onJumpToQuestion(turn.question_index)}>
                        重新練習第 {turn.question_index + 1} 題
                      </Button>
                    </div>
                  )}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </Card>
  )
}

export function InterviewView(
  { active, activeProfile, seed }:
  { active?: boolean; activeProfile?: CandidateProfile | null; seed?: Seed | null },
) {
  const [sessions, setSessions] = useState<Session[]>([])
  const [currentKey, setCurrentKey] = useState<string | null>(null)
  const [packages, setPackages] = useState<PkgPick[]>([])
  const [savedSessions, setSavedSessions] = useState<InterviewSessionSummary[]>([])
  const [manualJd, setManualJd] = useState("")
  const [cleanJdWithAi, setCleanJdWithAi] = useState(true)
  const taskRefs = useRef<Record<string, { taskId: string; ctrl: AbortController }>>({})

  const cur = sessions.find((s) => s.key === currentKey) || null
  const patch = (key: string, p: Partial<Session>) =>
    setSessions((ss) => ss.map((s) => (s.key === key ? { ...s, ...p } : s)))

  function startTask(key: string, prefix: string) {
    const previous = taskRefs.current[key]
    if (previous) {
      void stopTask(previous.taskId).catch(() => undefined)
      previous.ctrl.abort()
    }
    const ctrl = new AbortController()
    const taskId = newTaskId(`${prefix}-${key.replace(/[^a-zA-Z0-9_-]/g, "")}`)
    taskRefs.current[key] = { taskId, ctrl }
    return { taskId, ctrl }
  }

  function finishTask(key: string, ctrl: AbortController) {
    if (taskRefs.current[key]?.ctrl === ctrl) delete taskRefs.current[key]
  }

  async function stopSessionTask(key: string) {
    const current = taskRefs.current[key]
    if (!current) return
    try {
      await stopTask(current.taskId)
    } catch {
      // 停止端點失敗時仍中止前端等待。
    } finally {
      current.ctrl.abort()
      delete taskRefs.current[key]
      patch(key, { loading: false, busy: false, error: "已停止任務" })
    }
  }

  async function loadPackages() {
    try {
      const d = await (await fetch("/api/history")).json()
      setPackages(((d.packages || []) as PkgPick[]).filter((p) => p.status !== "running"))
    } catch { /* 靜默 */ }
  }

  async function loadSavedSessions() {
    try {
      const d = await (await fetch("/api/interview/sessions")).json()
      setSavedSessions((d.sessions || []) as InterviewSessionSummary[])
    } catch { /* 靜默 */ }
  }

  // 依某份 JD 出題（建立/重啟 session 的核心，後端自動建立新練習紀錄）。
  async function beginQuestions(key: string, jd: string, profile: UserProfile | null, titleOverride?: string) {
    const sessionTitle = titleOverride || sessions.find((s) => s.key === key)?.title || jdTitle(jd)
    patch(key, {
      loading: true,
      error: "",
      jd,
      compactJd: "",
      jdCleanMeta: null,
      profile,
      sessionId: null,
      questions: [],
      idx: 0,
      answer: "",
      feedback: null,
      turns: [],
      summary: null,
      startUsage: null,
      summaryUsage: null,
      totalInputTokens: 0,
      totalOutputTokens: 0,
      totalUncachedInputTokens: 0,
      totalCacheReadTokens: 0,
      totalCostUsd: 0,
    })
    const { taskId, ctrl } = startTask(key, "interview-start")
    try {
      const r = await fetch("/api/interview/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: ctrl.signal,
        body: JSON.stringify({
          jd_text: jd,
          title: sessionTitle,
          profile,
          clean_jd: cleanJdWithAi,
          task_id: taskId,
        }),
      })
      const d = await r.json()
      if (!r.ok) { patch(key, { loading: false, error: d.error || "啟動失敗" }); return }
      const qs: InterviewQuestion[] = d.questions || []
      if (!qs.length) { patch(key, { loading: false, error: "AI 暫時無法出題，請稍後再試或換一份 JD。" }); return }
      const u = (d.usage || null) as InterviewUsage | null
      const totals = d.session_totals
      patch(key, {
        loading: false,
        questions: qs,
        compactJd: d.compact_jd_text || "",
        jdCleanMeta: d.jd_clean_meta || null,
        sessionId: typeof d.session_id === "number" ? d.session_id : null,
        startUsage: u,
        totalInputTokens: totals?.total_input_tokens ?? (u?.input_tokens || 0),
        totalOutputTokens: totals?.total_output_tokens ?? (u?.output_tokens || 0),
        totalUncachedInputTokens: totals?.total_uncached_input_tokens ?? (u?.uncached_input_tokens || 0),
        totalCacheReadTokens: totals?.total_cache_read_tokens ?? (u?.cache_read_tokens || 0),
        totalCostUsd: totals?.total_cost_usd ?? (u?.cost_usd || 0),
      })
      void loadSavedSessions()
    } catch (e) {
      if ((e as Error)?.name === "AbortError") {
        patch(key, { loading: false, error: "已停止任務" })
        return
      }
      patch(key, { loading: false, error: "連線發生問題，請確認伺服器是否啟動。" })
    } finally {
      finishTask(key, ctrl)
    }
  }

  // 用已知 JD 開一個新 session（手動貼 JD / 從「我的投遞包」帶入）。
  async function startSession(key: string, title: string, jd: string, profile: UserProfile | null) {
    if (!jd.trim()) return
    if (sessions.some((s) => s.key === key)) { setCurrentKey(key); return }
    setSessions((ss) => [...ss, newSession(key, title, jd, profile)])
    setCurrentKey(key)
    await beginQuestions(key, jd, profile, title)
  }

  // 從「我的投遞包」選一筆：先建 session（立即顯示出題中），再抓 JD 出題。
  async function startPackageSession(p: PkgPick) {
    const key = `pkg-${p.id}-${Date.now()}`
    const title = p.company ? `${p.company}｜${p.job_title}` : p.job_title
    setSessions((ss) => [...ss, newSession(key, title)])
    setCurrentKey(key)
    try {
      const d = await (await fetch(`/api/history/${p.id}`)).json()
      if (!d.jd_text) { patch(key, { loading: false, error: "這筆投遞包沒有可用的 JD。" }); return }
      await beginQuestions(key, d.jd_text, d.profile ?? activeProfile?.profile ?? null, title)
    } catch {
      patch(key, { loading: false, error: "載入投遞包失敗，請稍後再試。" })
    }
  }

  // 從「面試練習紀錄」打開已存檔的練習（可回顧完整問答與 Token，或從未答題目繼續練習）。
  async function openSavedSession(sid: number) {
    const key = `saved-${sid}`
    const existing = sessions.find((s) => s.key === key || s.sessionId === sid)
    if (existing) {
      setCurrentKey(existing.key)
      return
    }
    setSessions((ss) => [...ss, newSession(key, `練習紀錄 #${sid}`)])
    setCurrentKey(key)
    try {
      const r = await fetch(`/api/interview/sessions/${sid}`)
      const d = (await r.json()) as InterviewSessionDetail & { error?: string }
      if (!r.ok) {
        patch(key, { loading: false, error: d.error || "無法載入練習紀錄" })
        return
      }
      const qs = d.questions || []
      const turns = d.turns || []
      const answeredSet = new Set(turns.map((t) => t.question_index))
      let nextIdx = qs.findIndex((_, idx) => !answeredSet.has(idx))
      if (nextIdx < 0) nextIdx = Math.max(0, qs.length - 1)
      const currentTurn = turns.find((t) => t.question_index === nextIdx) || null

      patch(key, {
        loading: false,
        sessionId: d.id,
        title: d.title || `練習紀錄 #${d.id}`,
        jd: d.jd_text || "",
        compactJd: d.compact_jd_text || "",
        jdCleanMeta: d.jd_clean_meta || null,
        profile: d.profile ?? activeProfile?.profile ?? null,
        questions: qs,
        idx: nextIdx,
        answer: currentTurn ? currentTurn.answer : "",
        feedback: currentTurn ? currentTurn.feedback : null,
        turns,
        summary: d.summary || null,
        startUsage: d.start_usage || null,
        summaryUsage: d.summary_usage || null,
        totalInputTokens: d.total_input_tokens || 0,
        totalOutputTokens: d.total_output_tokens || 0,
        totalUncachedInputTokens: d.total_uncached_input_tokens || 0,
        totalCacheReadTokens: d.total_cache_read_tokens || 0,
        totalCostUsd: d.total_cost_usd || 0,
      })
    } catch {
      patch(key, { loading: false, error: "載入練習紀錄失敗，請稍後再試。" })
    }
  }

  async function deleteSavedSession(sid: number, e: MouseEvent) {
    e.stopPropagation()
    try {
      await fetch(`/api/interview/sessions/${sid}`, { method: "DELETE" })
      setSavedSessions((prev) => prev.filter((s) => s.id !== sid))
      setSessions((ss) => ss.filter((s) => s.sessionId !== sid))
    } catch { /* 靜默 */ }
  }

  function closeSession(key: string) {
    void stopSessionTask(key)
    setSessions((ss) => ss.filter((s) => s.key !== key))
    if (currentKey === key) {
      setCurrentKey(null)
      void loadSavedSessions()
    }
  }

  async function loadSample() {
    const j = await (await fetch("/api/sample")).json()
    setManualJd(j.jd_text)
  }

  function setAnswer(v: string) { if (cur) patch(cur.key, { answer: v }) }

  function jumpToQuestion(qIdx: number) {
    if (!cur || qIdx < 0 || qIdx >= cur.questions.length) return
    const prevTurn = cur.turns.find((t) => t.question_index === qIdx)
    patch(cur.key, {
      summary: null,
      idx: qIdx,
      answer: prevTurn ? prevTurn.answer : "",
      feedback: null,
      error: "",
    })
  }

  async function submitAnswer() {
    if (!cur || !cur.answer.trim() || cur.busy) return
    const key = cur.key
    patch(key, { busy: true, error: "" })
    const { taskId, ctrl } = startTask(key, "interview-answer")
    try {
      const q = cur.questions[cur.idx]
      const r = await fetch("/api/interview/answer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: ctrl.signal,
        body: JSON.stringify({
          jd_text: cur.jd,
          compact_jd_text: cur.compactJd,
          question: q.question,
          category: q.category || "",
          question_index: cur.idx,
          session_id: cur.sessionId,
          answer: cur.answer,
          profile: cur.profile,
          task_id: taskId,
        }),
      })
      const d = (await r.json()) as AnswerFeedback & { error?: string }
      if (!r.ok) { patch(key, { busy: false, error: d.error || "評分失敗" }); return }

      const turnUsage = d.usage
      const existingTurn = cur.turns.find((t) => t.question_index === cur.idx)
      const prevCum = existingTurn?.cumulative_usage || existingTurn?.usage
      const cumUsage: InterviewUsage | undefined = turnUsage
        ? {
            input_tokens: (prevCum?.input_tokens || 0) + (turnUsage.input_tokens || 0),
            output_tokens: (prevCum?.output_tokens || 0) + (turnUsage.output_tokens || 0),
            uncached_input_tokens: (prevCum?.uncached_input_tokens || 0) + (turnUsage.uncached_input_tokens || 0),
            cache_read_tokens: (prevCum?.cache_read_tokens || 0) + (turnUsage.cache_read_tokens || 0),
            cache_creation_tokens: (prevCum?.cache_creation_tokens || 0) + (turnUsage.cache_creation_tokens || 0),
            thinking_tokens: (prevCum?.thinking_tokens || 0) + (turnUsage.thinking_tokens || 0),
            total_tokens: (prevCum?.total_tokens || 0) + (turnUsage.total_tokens || 0),
            cost_usd: (prevCum?.cost_usd || 0) + (turnUsage.cost_usd || 0),
            latency_ms: (prevCum?.latency_ms || 0) + (turnUsage.latency_ms || 0),
            calls: (prevCum?.calls || 0) + (turnUsage.calls || 0),
            backend: turnUsage.backend || prevCum?.backend,
            harness_mode: turnUsage.harness_mode || prevCum?.harness_mode,
          }
        : prevCum

      const newTurn: InterviewTurnRecord = {
        question_index: cur.idx,
        category: q.category || "",
        question: q.question,
        answer: cur.answer,
        score: d.score,
        feedback: d,
        usage: turnUsage,
        cumulative_usage: cumUsage,
        prompt_snapshot: d.prompt_snapshot,
        attempts: (existingTurn?.attempts || 0) + 1,
        answered_at: new Date().toISOString(),
      }
      const nextTurns = [
        ...cur.turns.filter((t) => t.question_index !== cur.idx),
        newTurn,
      ].sort((a, b) => a.question_index - b.question_index)

      const totals = d.session_totals
      patch(key, {
        busy: false,
        feedback: d,
        turns: nextTurns,
        compactJd: d.compact_jd_text || cur.compactJd,
        jdCleanMeta: d.jd_clean_meta || cur.jdCleanMeta,
        totalInputTokens: totals
          ? totals.total_input_tokens
          : cur.totalInputTokens + (turnUsage?.input_tokens || 0),
        totalOutputTokens: totals
          ? totals.total_output_tokens
          : cur.totalOutputTokens + (turnUsage?.output_tokens || 0),
        totalUncachedInputTokens: totals?.total_uncached_input_tokens !== undefined
          ? totals.total_uncached_input_tokens
          : cur.totalUncachedInputTokens + (turnUsage?.uncached_input_tokens || 0),
        totalCacheReadTokens: totals?.total_cache_read_tokens !== undefined
          ? totals.total_cache_read_tokens
          : cur.totalCacheReadTokens + (turnUsage?.cache_read_tokens || 0),
        totalCostUsd: totals
          ? totals.total_cost_usd
          : cur.totalCostUsd + (turnUsage?.cost_usd || 0),
      })
      void loadSavedSessions()
    } catch (e) {
      if ((e as Error)?.name === "AbortError") {
        patch(key, { busy: false, error: "已停止任務" })
        return
      }
      patch(key, { busy: false, error: "連線發生問題。" })
    } finally {
      finishTask(key, ctrl)
    }
  }

  async function next() {
    if (!cur) return
    const key = cur.key
    if (cur.idx < cur.questions.length - 1) {
      const nextIdx = cur.idx + 1
      const existingNext = cur.turns.find((t) => t.question_index === nextIdx)
      patch(key, {
        idx: nextIdx,
        answer: existingNext ? existingNext.answer : "",
        feedback: existingNext ? existingNext.feedback : null,
      })
      return
    }
    patch(key, { busy: true, error: "" })
    const { taskId, ctrl } = startTask(key, "interview-summary")
    try {
      const r = await fetch("/api/interview/summary", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: ctrl.signal,
        body: JSON.stringify({
          jd_text: cur.jd,
          compact_jd_text: cur.compactJd,
          session_id: cur.sessionId,
          transcript: cur.turns.map((t) => ({ question: t.question, answer: t.answer })),
          profile: cur.profile,
          task_id: taskId,
        }),
      })
      const d = (await r.json()) as InterviewSummary & { error?: string }
      if (!r.ok) { patch(key, { busy: false, error: d.error || "總評失敗" }); return }
      const sumUsage = d.usage || null
      const totals = d.session_totals
      patch(key, {
        busy: false,
        summary: d,
        summaryUsage: sumUsage,
        compactJd: d.compact_jd_text || cur.compactJd,
        jdCleanMeta: d.jd_clean_meta || cur.jdCleanMeta,
        totalInputTokens: totals
          ? totals.total_input_tokens
          : cur.totalInputTokens + (sumUsage?.input_tokens || 0),
        totalOutputTokens: totals
          ? totals.total_output_tokens
          : cur.totalOutputTokens + (sumUsage?.output_tokens || 0),
        totalUncachedInputTokens: totals?.total_uncached_input_tokens !== undefined
          ? totals.total_uncached_input_tokens
          : cur.totalUncachedInputTokens + (sumUsage?.uncached_input_tokens || 0),
        totalCacheReadTokens: totals?.total_cache_read_tokens !== undefined
          ? totals.total_cache_read_tokens
          : cur.totalCacheReadTokens + (sumUsage?.cache_read_tokens || 0),
        totalCostUsd: totals
          ? totals.total_cost_usd
          : cur.totalCostUsd + (sumUsage?.cost_usd || 0),
      })
      void loadSavedSessions()
    } catch (e) {
      if ((e as Error)?.name === "AbortError") {
        patch(key, { busy: false, error: "已停止任務" })
        return
      }
      patch(key, { busy: false, error: "連線發生問題。" })
    } finally {
      finishTask(key, ctrl)
    }
  }

  // 從「我的投遞包」用該份 JD + 履歷直接開面試（由 seed.nonce 外部訊號觸發）。
  useEffect(() => {
    if (!seed?.jd) return
    const timer = window.setTimeout(() => {
      void startSession("seed-" + seed.nonce, jdTitle(seed.jd), seed.jd, seed.profile ?? activeProfile?.profile ?? null)
    }, 0)
    return () => window.clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seed?.nonce])

  // 切到此分頁、且在挑選畫面時載入「我的投遞包」與「面試練習紀錄」清單。
  useEffect(() => {
    if (active && currentKey === null) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      void loadPackages()
      void loadSavedSessions()
    }
  }, [active, currentKey])

  const tabs = (sessions.length > 0 || currentKey !== null) && (
    <div className="flex flex-wrap items-center gap-1.5 mb-4">
      {sessions.map((s) => (
        <div key={s.key}
          className={`inline-flex items-center gap-1.5 pl-3 pr-1.5 py-1.5 rounded-lg text-sm border ${
            s.key === currentKey ? "bg-brand-600 text-white border-brand-600"
              : "bg-white border-slate-300 text-slate-600 hover:bg-slate-50"}`}>
          <button onClick={() => setCurrentKey(s.key)} className="truncate max-w-[11rem]">{s.title}</button>
          {s.loading ? <Loader2 className="w-3 h-3 animate-spin" />
            : s.summary ? <CheckCircle2 className="w-3 h-3" /> : null}
          <button onClick={() => closeSession(s.key)} aria-label={`關閉 ${s.title}`}
            className="rounded hover:bg-black/10 p-0.5"><X className="w-3 h-3" /></button>
        </div>
      ))}
      <button onClick={() => { setCurrentKey(null); void loadSavedSessions() }}
        className={`px-3 py-1.5 rounded-lg text-sm border border-dashed transition focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300 ${
          currentKey === null
            ? "border-brand-400 bg-brand-50 text-brand-700 font-medium"
            : "border-slate-300 text-slate-500 hover:bg-slate-50"
        }`}>
        ＋ 新面試／練習紀錄
      </button>
    </div>
  )

  // ---- 挑選與歷史紀錄畫面（沒有選定 session）----
  if (!cur) {
    return (
      <div className="space-y-5">
        {tabs}

        {savedSessions.length > 0 && (
          <Card className="p-5">
            <div className="flex items-center justify-between gap-2 mb-1">
              <h3 className="font-semibold flex items-center gap-2">
                <ClipboardList className="w-4 h-4 text-brand-600" />面試練習紀錄（{savedSessions.length}）
              </h3>
              <span className="text-xs text-slate-400">每次問答與 Token 消耗皆已自動保存</span>
            </div>
            <p className="text-sm text-slate-500 mb-3">
              點選紀錄可回顧所有題目、你的回答、AI STAR 改寫與逐題 Input / Output Token 數量；未完成的練習可直接接著答。
            </p>
            <div className="space-y-2 max-h-80 overflow-auto">
              {savedSessions.map((item) => {
                const done = item.status === "completed"
                const scoreVal = item.overall_score
                const cost = fmtCost(item.total_cost_usd)
                return (
                  <div
                    key={item.id}
                    onClick={() => openSavedSession(item.id)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); void openSavedSession(item.id) } }}
                    className="w-full flex items-center gap-3 p-3 rounded-lg border border-slate-200 hover:border-brand-300 hover:bg-brand-50/40 transition text-left cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300"
                  >
                    <div className={`shrink-0 w-11 h-11 rounded-lg grid place-items-center font-bold text-white text-xs ${
                      scoreVal === null
                        ? "bg-slate-400"
                        : scoreVal >= 80
                          ? "bg-emerald-600"
                          : scoreVal >= 60
                            ? "bg-amber-500"
                            : "bg-slate-500"
                    }`}>
                      {scoreVal !== null ? scoreVal : `${item.answered_count}/${item.question_count}`}
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <p className="font-medium text-slate-800 truncate">{item.title}</p>
                        <Badge tone={done ? "emerald" : "amber"}>
                          {done ? "已完成" : `進行中 ${item.answered_count}/${item.question_count}`}
                        </Badge>
                      </div>
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-slate-500 mt-0.5">
                        <span>{fmtDate(item.updated_at || item.created_at)}</span>
                        <span className="font-mono text-slate-600">
                          {(item.total_cache_read_tokens || 0) > 0
                            ? `新輸入 ${fmtNum(item.total_uncached_input_tokens || 0)} · 快取 ${fmtNum(item.total_cache_read_tokens)} · Out ${fmtNum(item.total_output_tokens)} tokens`
                            : `Input ${fmtNum(item.total_input_tokens)} · Output ${fmtNum(item.total_output_tokens)} tokens`}
                        </span>
                        {cost && <span className="font-mono text-amber-700">{cost}</span>}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={(e) => deleteSavedSession(item.id, e)}
                      aria-label={`刪除 ${item.title}`}
                      title="刪除練習紀錄"
                      className="shrink-0 p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-300"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                )
              })}
            </div>
          </Card>
        )}

        {packages.length > 0 && (
          <Card className="p-5">
            <h3 className="font-semibold mb-1 flex items-center gap-2">
              <Archive className="w-4 h-4 text-brand-600" />用「我的投遞包」開始模擬
            </h3>
            <p className="text-sm text-slate-500 mb-3">選一筆投遞包，用它的 JD 與履歷開一個獨立的面試對話。</p>
            <div className="space-y-2 max-h-72 overflow-auto">
              {packages.map((p) => (
                <button key={p.id} onClick={() => startPackageSession(p)}
                  className="w-full flex items-center gap-3 p-3 rounded-lg border border-slate-200 hover:border-brand-300 hover:bg-brand-50/40 transition text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300">
                  <div className={`shrink-0 w-10 h-10 rounded-lg grid place-items-center font-bold text-white text-sm ${
                    p.match_score >= 80 ? "bg-emerald-600" : p.match_score >= 60 ? "bg-amber-500" : "bg-slate-400"}`}>
                    {p.match_score}
                  </div>
                  <div className="min-w-0">
                    <p className="font-medium text-slate-800 truncate">{p.job_title}</p>
                    <p className="text-xs text-slate-500 truncate">{p.company || "—"}</p>
                  </div>
                  <ArrowRight className="w-4 h-4 text-slate-400 ml-auto shrink-0" />
                </button>
              ))}
            </div>
          </Card>
        )}

        <Card className="p-5">
          <p className="text-sm text-slate-600 mb-2">
            {packages.length > 0 ? "或貼上" : "貼上"}目標職缺 JD，AI 面試官會依你的履歷出題、逐題給回饋並記錄每次問答的 Token 用量。
          </p>
          <div className="mb-3 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-600 flex items-center gap-2">
            <UserRound className="w-4 h-4 text-slate-400 shrink-0" />
            {activeProfile
              ? <>目前使用 Profile：<span className="font-medium text-slate-800">{profileDisplayName(activeProfile.profile)}</span></>
              : "目前未選 Profile；開始後會使用範例背景示意。"}
          </div>
          <label className="mb-3 flex items-start gap-2 rounded-lg border border-indigo-100 bg-indigo-50/50 px-3 py-2 text-xs text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={cleanJdWithAi}
              onChange={(e) => setCleanJdWithAi(e.target.checked)}
              className="mt-0.5 rounded border-slate-300 text-brand-600 focus:ring-brand-300"
            />
            <span>
              <strong className="font-medium text-indigo-900">開局先用最便宜模型 + low effort 清洗 JD（推薦）</strong>：
              自動濾除勞健保、禮券、員工旅遊等非核心福利雜訊，100% 保留技術要求與職責並快取重用，可在練習中對照清洗前後內容。
            </span>
          </label>
          <textarea
            className="w-full border border-slate-300 rounded-lg p-3 text-sm h-32 focus:outline-none focus:ring-2 focus:ring-brand-200"
            placeholder="貼上職缺 JD 文字…" value={manualJd} onChange={(e) => setManualJd(e.target.value)} />
          <div className="flex flex-wrap gap-2 mt-3">
            <Button icon={MessagesSquare} disabled={!manualJd.trim()}
              onClick={() => { startSession("manual-" + Date.now(), jdTitle(manualJd), manualJd, activeProfile?.profile ?? null); setManualJd("") }}>
              開始面試
            </Button>
            <Button variant="secondary" onClick={loadSample}>載入範例 JD</Button>
          </div>
        </Card>

        {!activeProfile && packages.length === 0 && savedSessions.length === 0 && sessions.length === 0 && (
          <Card className="p-2">
            <EmptyState icon={MessagesSquare} title="先到「自動找職缺」或「履歷健檢」提供履歷"
              desc="面試官會依你的真實背景出題；沒有履歷時會用範例背景示意。" />
          </Card>
        )}
      </div>
    )
  }

  // ---- 出題中 ----
  if (cur.loading) {
    return (
      <div>
        {tabs}
        <Card className="p-8">
          <div className="flex flex-col items-center gap-3 text-slate-500">
            <Loader2 className="w-7 h-7 animate-spin text-brand-500" />
            <p className="text-sm">正在為「{cur.title}」準備題目或載入練習紀錄…</p>
            <Button variant="danger" icon={XCircle} onClick={() => stopSessionTask(cur.key)}>停止</Button>
          </div>
        </Card>
      </div>
    )
  }

  // ---- 出題失敗 ----
  if (cur.error && !cur.questions.length) {
    return (
      <div>
        {tabs}
        <Card className="p-6">
          <p className="text-sm text-rose-600 mb-3 flex items-center gap-2"><AlertTriangle className="w-4 h-4" />{cur.error}</p>
          <Button variant="secondary" icon={RefreshCw} onClick={() => beginQuestions(cur.key, cur.jd, cur.profile, cur.title)}>重試出題</Button>
        </Card>
      </div>
    )
  }

  // ---- 總評 ＋ 完整問答與 Token 明細 ----
  if (cur.summary) {
    return (
      <div className="space-y-4 animate-fade-in-up">
        {tabs}
        <SessionTokenBar session={cur} />
        <Card className="p-6 flex flex-col sm:flex-row sm:items-center gap-6">
          <ScoreRing score={cur.summary.overall_score} size={110} />
          <div className="space-y-2">
            <h2 className="text-lg font-bold">面試總評 · {cur.title}</h2>
            <p className="text-sm text-slate-600 leading-relaxed">{cur.summary.summary}</p>
            <UsageInline usage={cur.summaryUsage || cur.summary.usage} prefix="總評消耗：" />
          </div>
        </Card>
        {cur.summary.advice.length > 0 && (
          <Card className="p-5">
            <h3 className="font-bold mb-2 flex items-center gap-2"><AlertTriangle className="w-4 h-4 text-amber-500" />接下來最該補強</h3>
            <ul className="list-disc pl-5 text-sm space-y-1 text-slate-700">
              {cur.summary.advice.map((a, i) => <li key={i}>{a}</li>)}
            </ul>
          </Card>
        )}
        <TurnHistoryList
          turns={cur.turns}
          startUsage={cur.startUsage}
          summaryUsage={cur.summaryUsage || cur.summary.usage}
          defaultExpandedAll
          onJumpToQuestion={jumpToQuestion}
        />
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" icon={RefreshCw} onClick={() => beginQuestions(cur.key, cur.jd, cur.profile, cur.title)}>
            用同職缺再開一場新練習
          </Button>
        </div>
      </div>
    )
  }

  // ---- 逐題練習 ----
  const q = cur.questions[cur.idx]
  return (
    <div className="space-y-4">
      {tabs}
      <SessionTokenBar session={cur} />

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-sm text-slate-500 mr-1">{cur.title}｜</span>
          {cur.questions.map((_, i) => {
            const answered = cur.turns.some((t) => t.question_index === i)
            const isCurrent = i === cur.idx
            return (
              <button
                key={i}
                type="button"
                disabled={cur.busy}
                onClick={() => {
                  const prev = cur.turns.find((t) => t.question_index === i)
                  patch(cur.key, {
                    idx: i,
                    answer: prev ? prev.answer : (i === cur.idx ? cur.answer : ""),
                    feedback: prev ? prev.feedback : null,
                    error: "",
                  })
                }}
                className={`w-7 h-7 rounded-md text-xs font-medium border transition ${
                  isCurrent
                    ? "bg-brand-600 text-white border-brand-600"
                    : answered
                      ? "bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100"
                      : "bg-white text-slate-500 border-slate-200 hover:bg-slate-50"
                }`}
                title={`第 ${i + 1} 題${answered ? "（已作答）" : ""}`}
              >
                {i + 1}
              </button>
            )
          })}
        </div>
        <div className="flex items-center gap-2">
          {cur.busy && <Button variant="danger" size="sm" icon={XCircle} onClick={() => stopSessionTask(cur.key)}>停止</Button>}
          <Button variant="ghost" size="sm" icon={RefreshCw} disabled={cur.busy}
            onClick={() => beginQuestions(cur.key, cur.jd, cur.profile, cur.title)}>
            重新出題開新場
          </Button>
        </div>
      </div>

      <Card className="p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
          <div className="flex items-center gap-2">
            {q?.category && <Badge tone="brand">{q.category}</Badge>}
            <span className="text-xs text-slate-400">面試官提問（第 {cur.idx + 1} / {cur.questions.length} 題）</span>
          </div>
          {cur.idx === 0 && cur.startUsage && (cur.startUsage.input_tokens > 0 || cur.startUsage.output_tokens > 0) && (
            <span className="text-[11px] font-mono text-slate-400">
              出題消耗：In {fmtNum(cur.startUsage.input_tokens)} · Out {fmtNum(cur.startUsage.output_tokens)}
            </span>
          )}
        </div>
        <p className="text-base font-medium text-slate-900">{q?.question}</p>
      </Card>

      {!cur.feedback ? (
        <Card className="p-5">
          <textarea
            className="w-full border border-slate-300 rounded-lg p-3 text-sm h-36 focus:outline-none focus:ring-2 focus:ring-brand-200"
            placeholder="輸入你的回答…（送出後將自動保存題目、回答、教練回饋與本次 Token 用量）"
            value={cur.answer}
            onChange={(e) => setAnswer(e.target.value)}
          />
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Button onClick={submitAnswer} loading={cur.busy} disabled={!cur.answer.trim()} icon={CheckCircle2}>送出回答</Button>
            {cur.busy && <Button variant="danger" icon={XCircle} onClick={() => stopSessionTask(cur.key)}>停止</Button>}
          </div>
        </Card>
      ) : (
        <Card className="p-5 avoid-break animate-fade-in-up">
          {cur.feedback.feedback_mode === "fallback" && (
            <div className="mb-3 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2.5 text-xs text-amber-900 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
              <div>
                <p className="font-semibold">AI 引擎未連線成功，以下暫由本機規則備援產生（非完整 AI 教練改寫）</p>
                {cur.feedback.fallback_reason && (
                  <p className="mt-0.5 text-amber-800 break-words">原因：{cur.feedback.fallback_reason}</p>
                )}
                <p className="mt-0.5 text-amber-700">請點右上角模型選擇器確認已切換至可用的 AI 引擎（如 Antigravity CLI）並測試連線。</p>
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-4 mb-3">
            <ScoreRing score={cur.feedback.score} size={84} />
            <div className="space-y-1.5">
              <div className="text-sm font-medium text-slate-700">這題的即時回饋（已自動記錄）</div>
              <UsageInline usage={cur.feedback.usage} prefix="本次問答消耗：" />
            </div>
          </div>

          <div className="mb-3">
            <p className="text-xs font-semibold text-slate-500 mb-1">你的原始回答</p>
            <p className="text-sm whitespace-pre-wrap rounded-lg border border-slate-200 bg-slate-50/70 p-2.5 text-slate-700">
              {cur.answer}
            </p>
          </div>

          {cur.feedback.strengths.length > 0 && (<>
            <p className="text-sm font-medium mt-2 mb-1 text-emerald-700 flex items-center gap-1"><CheckCircle2 className="w-4 h-4" />做得好</p>
            <ul className="list-disc pl-5 text-sm space-y-1 text-slate-700">{cur.feedback.strengths.map((s, i) => <li key={i}>{s}</li>)}</ul>
          </>)}
          {cur.feedback.matched_experiences && cur.feedback.matched_experiences.length > 0 && (
            <div className="mt-3 rounded-lg border border-brand-200 bg-brand-50/50 p-3">
              <p className="text-sm font-medium mb-1 text-brand-800 flex items-center gap-1.5">
                <Trophy className="w-4 h-4 text-brand-600 shrink-0" />可套用的履歷高價值經歷
              </p>
              <ul className="list-disc pl-5 text-sm space-y-1 text-slate-700">
                {cur.feedback.matched_experiences.map((m, i) => <li key={i}>{m}</li>)}
              </ul>
            </div>
          )}
          {cur.feedback.improvements.length > 0 && (<>
            <p className="text-sm font-medium mt-3 mb-1 text-amber-700 flex items-center gap-1"><AlertTriangle className="w-4 h-4" />具體調整建議</p>
            <ul className="list-disc pl-5 text-sm space-y-1 text-slate-700">{cur.feedback.improvements.map((s, i) => <li key={i}>{s}</li>)}</ul>
          </>)}
          {cur.feedback.quantification_guide && (
            <div className="mt-3 rounded-lg border border-indigo-200 bg-indigo-50/50 p-3">
              <p className="text-sm font-medium mb-1 text-indigo-800 flex items-center gap-1.5">
                <Gauge className="w-4 h-4 text-indigo-600 shrink-0" />這題該提供什麼量化數據？怎麼做量化評估？
              </p>
              <p className="text-sm whitespace-pre-wrap leading-relaxed text-slate-700">{cur.feedback.quantification_guide}</p>
            </div>
          )}
          {cur.feedback.sample_answer && (<>
            <p className="text-sm font-medium mt-3 mb-1 text-slate-800 flex items-center gap-1.5">
              <Sparkles className="w-4 h-4 text-brand-600 shrink-0" />依你的履歷與回答改寫的 STAR 示範答法
            </p>
            <p className="text-sm whitespace-pre-wrap leading-relaxed text-slate-700 bg-slate-50 border border-slate-200 rounded-lg p-3">{cur.feedback.sample_answer}</p>
          </>)}

          <PromptInspector snapshot={cur.feedback.prompt_snapshot} />

          <div className="mt-4 flex flex-wrap items-center gap-2">
            <Button onClick={next} loading={cur.busy} icon={ArrowRight}>
              {cur.idx < cur.questions.length - 1 ? "下一題" : "完成並看總評"}
            </Button>
            <Button
              variant="secondary"
              disabled={cur.busy}
              onClick={() => patch(cur.key, { feedback: null, error: "" })}
            >
              修改回答再練一次
            </Button>
            {cur.busy && <Button variant="danger" icon={XCircle} onClick={() => stopSessionTask(cur.key)}>停止</Button>}
          </div>
        </Card>
      )}

      {cur.error && <p className="text-sm text-rose-600">{cur.error}</p>}

      {cur.turns.length > 0 && (
        <TurnHistoryList
          turns={cur.turns}
          startUsage={cur.startUsage}
          summaryUsage={cur.summaryUsage}
          onJumpToQuestion={jumpToQuestion}
        />
      )}
    </div>
  )
}
