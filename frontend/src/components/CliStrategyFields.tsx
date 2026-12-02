import { useState } from "react"
import type { CliEffort, CliModel, CliModelDetectResult } from "../lib/useBackend"

interface Props {
  backend: string
  cliModel?: CliModel
  cliEffort?: CliEffort
  busy: boolean
  onModelChange: (backend: string, model: string) => void
  onEffortChange: (backend: string, effort: string) => void
  onDetectModels?: (backend: string) => Promise<CliModelDetectResult>
  compact?: boolean
}

export function CliStrategyFields({
  backend,
  cliModel,
  cliEffort,
  busy,
  onModelChange,
  onEffortChange,
  onDetectModels,
  compact = false,
}: Props) {
  const [detecting, setDetecting] = useState(false)
  const [detectMsg, setDetectMsg] = useState<{ ok: boolean; msg: string } | null>(null)

  const modelChoices = cliModel?.choices?.length ? cliModel.choices : ["auto"]
  const currentModel = cliModel?.current || "auto"
  const effortChoices = cliEffort?.choices?.length ? cliEffort.choices : ["auto"]
  const currentEffort = cliEffort?.current || "auto"
  const effortFixed = effortChoices.length <= 1

  async function handleDetect() {
    if (!onDetectModels) return
    setDetecting(true)
    setDetectMsg(null)
    try {
      const res = await onDetectModels(backend)
      setDetectMsg({ ok: res.ok, msg: res.message || (res.ok ? "偵測完成" : "偵測失敗") })
    } catch {
      setDetectMsg({ ok: false, msg: "偵測失敗，請稍後再試。" })
    } finally {
      setDetecting(false)
    }
  }

  return (
    <div className={compact ? "space-y-2" : "mt-3 space-y-2"}>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        <div>
          <div className="flex items-center justify-between mb-1">
            <label className="text-xs font-medium text-slate-500">模型 (Model)</label>
            {backend === "agy_cli" && onDetectModels && (
              <button
                type="button"
                onClick={handleDetect}
                disabled={busy || detecting}
                className="text-[11px] text-brand-600 hover:text-brand-700 disabled:opacity-50"
              >
                {detecting ? "偵測中…" : "偵測"}
              </button>
            )}
          </div>
          <select
            aria-label="CLI 模型"
            value={currentModel}
            disabled={busy || detecting}
            onChange={(e) => onModelChange(backend, e.target.value)}
            className="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-brand-200 disabled:opacity-50"
          >
            {modelChoices.map((c) => (
              <option key={c} value={c}>
                {c === "auto" ? "預設策略" : c}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-500 mb-1">
            推理強度 (Effort)
          </label>
          <select
            aria-label="CLI 推理強度"
            value={currentEffort}
            disabled={busy || effortFixed}
            onChange={(e) => onEffortChange(backend, e.target.value)}
            className="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-brand-200 disabled:opacity-50"
          >
            {effortChoices.map((c) => (
              <option key={c} value={c}>
                {c === "auto" ? "預設策略" : c}
              </option>
            ))}
          </select>
        </div>
      </div>

      {detectMsg && (
        <p className={`text-xs ${detectMsg.ok ? "text-emerald-600" : "text-rose-600"}`}>
          {detectMsg.msg}
        </p>
      )}
    </div>
  )
}
