import { useMemo, useState } from "react"

// 搜尋地點（縣市與海外地區，對應後端 app/sources/regions.py）。
export const COUNTIES = [
  "台北市", "新北市", "桃園市", "台中市", "台南市", "高雄市",
  "基隆市", "新竹縣市", "苗栗縣", "彰化縣", "南投縣", "雲林縣",
  "嘉義縣市", "屏東縣", "宜蘭縣", "花蓮縣", "台東縣",
]

export const OVERSEAS_REGIONS = ["美國", "日本", "澳洲", "荷蘭", "德國", "英國"]

export function RegionSelector({
  regions,
  onChange,
  disabled = false,
}: {
  regions: string[]
  onChange: (next: string[]) => void
  disabled?: boolean
}) {
  const [allRegionsOpen, setAllRegionsOpen] = useState(false)

  const displayedCounties = useMemo(() => {
    if (allRegionsOpen) return COUNTIES
    const selectedCounties = regions.filter((r) => COUNTIES.includes(r))
    return [...new Set([...COUNTIES.slice(0, 6), ...selectedCounties])]
  }, [allRegionsOpen, regions])

  const toggleRegion = (key: string) => {
    onChange(
      regions.includes(key)
        ? regions.filter((item) => item !== key)
        : [...regions, key],
    )
  }

  return (
    <div>
      <div className="flex flex-wrap gap-1.5">
        <button
          type="button"
          onClick={() => onChange([])}
          disabled={disabled}
          aria-pressed={regions.length === 0}
          className={`px-2.5 py-1 rounded-lg border text-xs transition focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300 disabled:opacity-50 ${
            regions.length === 0
              ? "bg-brand-600 text-white border-brand-600"
              : "bg-white border-slate-300 text-slate-600 hover:bg-slate-50"
          }`}
        >
          不限地區
        </button>
        {displayedCounties.map((c) => {
          const on = regions.includes(c)
          return (
            <button
              key={c}
              type="button"
              onClick={() => toggleRegion(c)}
              disabled={disabled}
              aria-pressed={on}
              className={`px-2.5 py-1 rounded-lg border text-xs transition focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300 disabled:opacity-50 ${
                on
                  ? "bg-brand-600 text-white border-brand-600"
                  : "bg-white border-slate-300 text-slate-600 hover:bg-slate-50"
              }`}
            >
              {c}
            </button>
          )
        })}
        <button
          type="button"
          onClick={() => setAllRegionsOpen((open) => !open)}
          disabled={disabled}
          className="px-2.5 py-1 text-xs font-medium text-brand-600 hover:text-brand-700 disabled:opacity-50"
        >
          {allRegionsOpen ? "收起其他縣市" : `其他 ${COUNTIES.length - 6} 個縣市`}
        </button>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <span className="text-xs font-medium text-slate-500 mr-0.5">海外地區：</span>
        {OVERSEAS_REGIONS.map((c) => {
          const on = regions.includes(c)
          return (
            <button
              key={c}
              type="button"
              onClick={() => toggleRegion(c)}
              disabled={disabled}
              aria-pressed={on}
              className={`px-2.5 py-1 rounded-lg border text-xs transition focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300 disabled:opacity-50 ${
                on
                  ? "bg-brand-600 text-white border-brand-600"
                  : "bg-white border-slate-300 text-slate-600 hover:bg-slate-50"
              }`}
            >
              {c}
            </button>
          )
        })}
      </div>
    </div>
  )
}
