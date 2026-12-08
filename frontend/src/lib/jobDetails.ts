import type { CompanyBrief, JobDetailData, JobPosting, SourceCompanyInfo } from "../types"

const jobDetailCache = new Map<string, JobDetailData>()
const companyInfoCache = new Map<string, SourceCompanyInfo>()
const companyBriefCache = new Map<string, CompanyBrief>()
const inFlightJobs = new Map<string, Promise<JobDetailData>>()
const inFlightCompanies = new Map<string, Promise<CompanyBrief>>()

const MAX_CONCURRENT_FETCHES = 2
let activeFetches = 0
const waitQueue: Array<() => void> = []

export class JobDetailFetchError extends Error {
  rateLimited: boolean
  constructor(message: string, rateLimited = false) {
    super(message)
    this.name = "JobDetailFetchError"
    this.rateLimited = rateLimited
  }
}

export function normalizeCompanyKey(company: string): string {
  return (company || "").trim().toLowerCase().replace(/\s+/g, " ")
}

async function runWithConcurrencyLimit<T>(fn: () => Promise<T>): Promise<T> {
  if (activeFetches >= MAX_CONCURRENT_FETCHES) {
    await new Promise<void>((resolve) => waitQueue.push(resolve))
  }
  activeFetches += 1
  try {
    return await fn()
  } finally {
    activeFetches -= 1
    const next = waitQueue.shift()
    if (next) next()
  }
}

export function getCachedJobDetail(url: string): JobDetailData | undefined {
  return jobDetailCache.get((url || "").trim())
}

export function getCachedCompanyBrief(company: string): CompanyBrief | undefined {
  return companyBriefCache.get(normalizeCompanyKey(company))
}

export function seedCompanyBriefCache(company: string, brief: CompanyBrief | null | undefined): void {
  const key = normalizeCompanyKey(company)
  if (!key || !brief) return
  companyBriefCache.set(key, brief)
}

export function clearJobDetailCaches(): void {
  jobDetailCache.clear()
  companyInfoCache.clear()
  companyBriefCache.clear()
  inFlightJobs.clear()
  inFlightCompanies.clear()
}

export async function fetchJobDetail(
  job: Pick<JobPosting, "url" | "company">,
  fetcher: typeof fetch = fetch,
): Promise<JobDetailData> {
  const url = (job.url || "").trim()
  if (!url) {
    throw new JobDetailFetchError("此職缺沒有詳細網址。")
  }
  const compKey = normalizeCompanyKey(job.company)
  const cached = jobDetailCache.get(url)
  if (cached) {
    if (!cached.company_info && compKey) {
      const compCached = companyInfoCache.get(compKey)
      if (compCached) {
        return { ...cached, company_info: compCached }
      }
    }
    return cached
  }

  const pending = inFlightJobs.get(url)
  if (pending) return pending

  const task = runWithConcurrencyLimit(async () => {
    const r = await fetcher("/api/jd/fetch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, company: job.company || "" }),
    })
    const payload = await r.json().catch(() => ({})) as Record<string, unknown>
    if (!r.ok) {
      const msg = typeof payload.error === "string" && payload.error
        ? payload.error
        : "無法讀取職缺詳細內容，請點「看原職缺」查看。"
      const rateLimited = Boolean(payload.rate_limited) || r.status === 429
      throw new JobDetailFetchError(msg, rateLimited)
    }
    const data: JobDetailData = {
      title: String(payload.title || ""),
      company: String(payload.company || job.company || ""),
      text: String(payload.text || ""),
      source: String(payload.source || ""),
      company_info: (payload.company_info as SourceCompanyInfo | null | undefined) ?? null,
      structured_jd: (payload.structured_jd as JobDetailData["structured_jd"]) ?? null,
      cached: Boolean(payload.cached),
    }
    const resolvedCompKey = normalizeCompanyKey(data.company || job.company)
    if (data.company_info && resolvedCompKey) {
      companyInfoCache.set(resolvedCompKey, data.company_info)
    } else if (!data.company_info && resolvedCompKey) {
      const compCached = companyInfoCache.get(resolvedCompKey)
      if (compCached) data.company_info = compCached
    }
    jobDetailCache.set(url, data)
    return data
  }).finally(() => {
    inFlightJobs.delete(url)
  })

  inFlightJobs.set(url, task)
  return task
}

export async function fetchCompanyResearch(
  company: string,
  fetcher: typeof fetch = fetch,
  options?: { forceRefresh?: boolean },
): Promise<CompanyBrief> {
  const name = (company || "").trim()
  if (!name) {
    throw new Error("缺少公司名稱")
  }
  const key = normalizeCompanyKey(name)
  const forceRefresh = Boolean(options?.forceRefresh)
  if (!forceRefresh) {
    const cached = companyBriefCache.get(key)
    if (cached) return cached
  }

  const pending = inFlightCompanies.get(key)
  if (pending && !forceRefresh) return pending

  const task = (async () => {
    const r = await fetcher("/api/company/research", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ company: name, force_refresh: forceRefresh }),
    })
    const payload = await r.json().catch(() => ({})) as Record<string, unknown>
    if (!r.ok) {
      const msg = typeof payload.error === "string" && payload.error
        ? payload.error
        : "公司情報查證失敗，請稍後再試。"
      throw new Error(msg)
    }
    const brief = payload.brief as CompanyBrief
    if (brief && !brief.data_limited) {
      companyBriefCache.set(key, brief)
    }
    return brief
  })().finally(() => {
    inFlightCompanies.delete(key)
  })

  inFlightCompanies.set(key, task)
  return task
}
