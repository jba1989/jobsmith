import { useEffect, useState } from "react"
import type { CandidateProfile, Preferences, UserProfile } from "../types"
import { clearLocalPersonalData } from "../lib/privacy"
import { CandidateProfileManager } from "../components/CandidateProfileManager"
import { RegionSelector } from "../components/jobs/RegionSelector"
import {
  EXPERIENCE_FILTER_OPTIONS,
  MIN_EXPERIENCE_FILTER_OPTIONS,
} from "../components/jobs/experience"
import type { SalaryUnit } from "../components/jobs/salaryFilter"
import { Card } from "../ui/Card"
import { Button } from "../ui/Button"
import { Settings2, CheckCircle2, Trash2, FileText } from "../ui/icons"

const TONES = ["自信專業", "務實低調", "親切熱忱", "簡潔有力"]

function split(s: string): string[] {
  return s.split(/[,，]/).map((x) => x.trim()).filter(Boolean)
}

export function PreferencesView(
  {
    value, onSave, onClearData, profiles, activeProfile, onSelectProfile,
    onSaveActiveProfile, onUpdateActiveProfile, onDeleteProfile, onClearActiveProfile,
  }:
  {
    value: Preferences
    onSave: (p: Preferences) => void
    onClearData?: () => void
    profiles: CandidateProfile[]
    activeProfile: CandidateProfile | null
    onSelectProfile: (p: CandidateProfile | null) => void
    onSaveActiveProfile: (label?: string) => void | Promise<void>
    onUpdateActiveProfile: (profile: UserProfile) => void
    onDeleteProfile: (id: string) => void
    onClearActiveProfile: () => void
  },
) {
  const [titles, setTitles] = useState((value.target_titles || []).join("、"))
  const [seniority, setSeniority] = useState(value.seniority || "")
  const [tone, setTone] = useState(value.tone || "")
  const [skills, setSkills] = useState((value.emphasize_skills || []).join("、"))
  const [preferredRegions, setPreferredRegions] = useState<string[]>(value.preferred_regions || [])
  const [prefMinExp, setPrefMinExp] = useState(value.preferred_min_experience_years || "")
  const [prefMaxExp, setPrefMaxExp] = useState(value.preferred_max_experience_years || "")
  const [prefSalaryUnit, setPrefSalaryUnit] = useState<SalaryUnit>(
    value.preferred_salary_unit === "annual" ? "annual" : "monthly",
  )
  const [prefMinSalary, setPrefMinSalary] = useState(value.preferred_min_salary || "")
  const [prefMaxSalary, setPrefMaxSalary] = useState(value.preferred_max_salary || "")
  const [prefIncludeUnknownSalary, setPrefIncludeUnknownSalary] = useState(
    value.preferred_include_unknown_salary ?? true,
  )
  const [busy, setBusy] = useState(false)
  const [clearing, setClearing] = useState(false)
  const [saved, setSaved] = useState(false)
  const [cleared, setCleared] = useState(false)
  const [clearError, setClearError] = useState("")
  const [diagnostics, setDiagnostics] = useState<{ error_log: string; log_dir: string } | null>(null)
  const [diagnosticsError, setDiagnosticsError] = useState("")
  const [openingLog, setOpeningLog] = useState(false)

  // 記憶是非同步載入的：value 由 {} 變成已存偏好時，把欄位同步回填，
  // 否則開「個人化」分頁會看到空白表單（甚至誤存空值蓋掉既有偏好）。
  // 這是「prop 改變時同步本地草稿」的刻意用法。
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setTitles((value.target_titles || []).join("、"))
    setSeniority(value.seniority || "")
    setTone(value.tone || "")
    setSkills((value.emphasize_skills || []).join("、"))
    setPreferredRegions(value.preferred_regions || [])
    setPrefMinExp(value.preferred_min_experience_years || "")
    setPrefMaxExp(value.preferred_max_experience_years || "")
    setPrefSalaryUnit(value.preferred_salary_unit === "annual" ? "annual" : "monthly")
    setPrefMinSalary(value.preferred_min_salary || "")
    setPrefMaxSalary(value.preferred_max_salary || "")
    setPrefIncludeUnknownSalary(value.preferred_include_unknown_salary ?? true)
  }, [value])

  useEffect(() => {
    fetch("/api/diagnostics")
      .then((r) => r.json())
      .then((d) => setDiagnostics(d))
      .catch(() => {})
  }, [])

  async function save() {
    setBusy(true); setSaved(false)
    const prefs: Preferences = {
      target_titles: split(titles), seniority: seniority.trim(),
      tone: tone.trim(), emphasize_skills: split(skills),
      preferred_regions: preferredRegions,
      preferred_min_experience_years: prefMinExp,
      preferred_max_experience_years: prefMaxExp,
      preferred_salary_unit: prefSalaryUnit,
      preferred_min_salary: prefMinSalary.trim(),
      preferred_max_salary: prefMaxSalary.trim(),
      preferred_include_unknown_salary: prefIncludeUnknownSalary,
    }
    try {
      const r = await fetch("/api/memory", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ preferences: prefs }),
      })
      if (r.ok) { onSave(prefs); setSaved(true) }
    } finally { setBusy(false) }
  }

  async function clearData() {
    const ok = window.confirm("這會清除本機履歷快取、搜尋紀錄、投遞包歷史與後端記住的履歷/偏好。確定要繼續？")
    if (!ok) return
    setClearing(true); setCleared(false); setClearError("")
    try {
      const r = await fetch("/api/privacy-data", { method: "DELETE" })
      if (!r.ok) throw new Error("clear failed")
      clearLocalPersonalData()
      setTitles(""); setSeniority(""); setTone(""); setSkills(""); setPreferredRegions([])
      setPrefMinExp(""); setPrefMaxExp(""); setPrefSalaryUnit("monthly")
      setPrefMinSalary(""); setPrefMaxSalary(""); setPrefIncludeUnknownSalary(true)
      onClearData?.()
      setCleared(true)
    } catch {
      setClearError("清除失敗，請稍後再試。")
    } finally {
      setClearing(false)
    }
  }

  async function openLogFolder() {
    setOpeningLog(true); setDiagnosticsError("")
    try {
      const r = await fetch("/api/diagnostics/open-log-folder", { method: "POST" })
      if (!r.ok) throw new Error("open failed")
    } catch {
      setDiagnosticsError("無法自動開啟資料夾，請手動開啟下方路徑。")
    } finally {
      setOpeningLog(false)
    }
  }

  const field = "w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand-200"
  return (
    <div className="max-w-3xl">
      <h2 className="font-semibold mb-1 flex items-center gap-2">
        <Settings2 className="w-5 h-5 text-brand-600" />個人化
      </h2>
      <p className="text-sm text-slate-500 mb-4">Profile 用來選履歷；偏好用來調整產出方向。兩者分開儲存與管理。</p>
      <Card className="p-5 mb-5">
        <CandidateProfileManager
          profiles={profiles}
          activeProfile={activeProfile}
          preferences={value}
          onSelectProfile={onSelectProfile}
          onSaveActiveProfile={onSaveActiveProfile}
          onUpdateActiveProfile={onUpdateActiveProfile}
          onDeleteProfile={onDeleteProfile}
          onClearActiveProfile={onClearActiveProfile}
        />
      </Card>
      <h3 className="font-semibold mb-1">產出偏好</h3>
      <p className="text-sm text-slate-500 mb-4">這些偏好會套用到客製履歷、求職信與面試準備，讓產出更貼近你的方向。</p>
      <Card className="p-5 space-y-4">
        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">目標職稱（可多個，用、或逗號分隔）</label>
          <input className={field} value={titles} onChange={(e) => setTitles(e.target.value)}
            placeholder="例：AI 工程師、後端工程師" />
        </div>
        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">目標層級 / 年資</label>
          <input className={field} value={seniority} onChange={(e) => setSeniority(e.target.value)}
            placeholder="例：資深、3-5 年" />
        </div>
        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">語氣</label>
          <div className="flex flex-wrap gap-2" role="group" aria-label="語氣">
            {TONES.map((t) => (
              <button key={t} type="button" onClick={() => setTone(t)} aria-pressed={tone === t}
                className={`px-3 py-1.5 rounded-lg text-sm border transition focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300 ${
                  tone === t ? "bg-brand-600 text-white border-brand-600" : "bg-white border-slate-300 text-slate-600 hover:bg-slate-50"
                }`}>{t}</button>
            ))}
          </div>
        </div>
        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">想強調的技能（可多個）</label>
          <input className={field} value={skills} onChange={(e) => setSkills(e.target.value)}
            placeholder="例：LLM、LangGraph、RAG" />
        </div>
        <div className="flex items-center gap-3 pt-1">
          <Button onClick={save} loading={busy} icon={CheckCircle2}>儲存偏好</Button>
          {saved && <span className="text-sm text-emerald-600 inline-flex items-center gap-1"><CheckCircle2 className="w-4 h-4" />已儲存</span>}
        </div>
      </Card>

      <h3 className="font-semibold mt-6 mb-1">預設篩選條件</h3>
      <p className="text-sm text-slate-500 mb-4">設定找職缺時的預設地點、年資與薪資範圍，會自動帶入搜尋表單並於 104 請求端先行過濾。</p>
      <Card className="p-5 space-y-4">
        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1.5">預設搜尋地點（選填、可多選）</label>
          <RegionSelector regions={preferredRegions} onChange={setPreferredRegions} disabled={busy} />
          <p className="text-xs text-slate-400 mt-1">
            儲存後，每次開啟找職缺頁面會自動帶入這裡設定的地區，不必每次重選。
          </p>
        </div>
        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1.5">預設搜尋年資條件（會帶入 104 請求篩選）</label>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="預設要求年資下限"
              value={prefMinExp}
              onChange={(e) => setPrefMinExp(e.target.value)}
              disabled={busy}
              className="border border-slate-300 rounded-lg px-2.5 py-1.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-brand-200 disabled:opacity-50"
            >
              {MIN_EXPERIENCE_FILTER_OPTIONS.map((o) => (
                <option key={o.value || "all-min"} value={o.value}>{o.label}</option>
              ))}
            </select>
            <span className="text-slate-400">–</span>
            <select
              aria-label="預設要求年資上限"
              value={prefMaxExp}
              onChange={(e) => setPrefMaxExp(e.target.value)}
              disabled={busy}
              className="border border-slate-300 rounded-lg px-2.5 py-1.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-brand-200 disabled:opacity-50"
            >
              {EXPERIENCE_FILTER_OPTIONS.map((o) => (
                <option key={o.value || "all-max"} value={o.value}>{o.label}</option>
              ))}
            </select>
          </div>
        </div>
        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1.5">預設搜尋薪資範圍（會帶入 104 請求篩選）</label>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <select
              aria-label="預設薪資單位"
              value={prefSalaryUnit}
              onChange={(e) => setPrefSalaryUnit(e.target.value === "annual" ? "annual" : "monthly")}
              disabled={busy}
              className="border border-slate-300 rounded-lg px-2.5 py-1.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-brand-200 disabled:opacity-50"
            >
              <option value="monthly">月薪</option>
              <option value="annual">年薪</option>
            </select>
            <input
              type="number"
              min="0"
              step="1000"
              inputMode="numeric"
              value={prefMinSalary}
              onChange={(e) => setPrefMinSalary(e.target.value)}
              disabled={busy}
              placeholder={prefSalaryUnit === "annual" ? "最低年薪" : "最低月薪"}
              className="w-28 border border-slate-300 rounded-lg px-2.5 py-1.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-brand-200 disabled:opacity-50"
            />
            <span className="text-slate-400">–</span>
            <input
              type="number"
              min="0"
              step="1000"
              inputMode="numeric"
              value={prefMaxSalary}
              onChange={(e) => setPrefMaxSalary(e.target.value)}
              disabled={busy}
              placeholder={prefSalaryUnit === "annual" ? "最高年薪" : "最高月薪"}
              className="w-28 border border-slate-300 rounded-lg px-2.5 py-1.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-brand-200 disabled:opacity-50"
            />
            <label className="inline-flex items-center gap-1.5 text-xs text-slate-500">
              <input
                type="checkbox"
                checked={prefIncludeUnknownSalary}
                onChange={(e) => setPrefIncludeUnknownSalary(e.target.checked)}
                disabled={busy}
                className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-300 disabled:opacity-50"
              />
              保留面議 / 未標示
            </label>
          </div>
          <p className="text-xs text-slate-400 mt-1">
            搜尋時可先用這裡的預設條件縮小 104 撈回的資料量，再用搜尋結果頁的篩選器彈性切換不同區間。
          </p>
        </div>
        <div className="flex items-center gap-3 pt-1">
          <Button onClick={save} loading={busy} icon={CheckCircle2}>儲存篩選條件</Button>
          {saved && <span className="text-sm text-emerald-600 inline-flex items-center gap-1"><CheckCircle2 className="w-4 h-4" />已儲存</span>}
        </div>
      </Card>
      <Card className="p-5 mt-5 border-rose-200 bg-rose-50/40">
        <h3 className="font-semibold text-sm text-rose-900 mb-1">清除個人資料</h3>
        <p className="text-sm text-rose-700 mb-3">
          清除本機履歷快取、搜尋紀錄、投遞包歷史，以及後端記住的履歷與偏好。AI 後端設定不會被清除。
        </p>
        <Button variant="danger" icon={Trash2} loading={clearing} onClick={clearData}>
          清除個人資料
        </Button>
        {cleared && (
          <span className="ml-3 text-sm text-emerald-700 inline-flex items-center gap-1">
            <CheckCircle2 className="w-4 h-4" />已清除
          </span>
        )}
        {clearError && <p className="text-sm text-rose-700 mt-2">{clearError}</p>}
      </Card>
      <Card className="p-5 mt-5">
        <h3 className="font-semibold text-sm text-slate-900 mb-1">錯誤記錄與回報</h3>
        <p className="text-sm text-slate-600 mb-3">
          如果 App 無法啟動、AI 後端失敗或畫面卡住，回報 issue 時請附上錯誤記錄。
        </p>
        <Button variant="secondary" icon={FileText} loading={openingLog} onClick={openLogFolder}>
          開啟錯誤記錄資料夾
        </Button>
        {diagnostics?.error_log && (
          <p className="text-xs text-slate-500 mt-3 break-all">
            error.log: {diagnostics.error_log}
          </p>
        )}
        {diagnosticsError && <p className="text-sm text-rose-600 mt-2">{diagnosticsError}</p>}
      </Card>
    </div>
  )
}
