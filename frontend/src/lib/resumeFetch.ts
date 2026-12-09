export interface ResumeFetchResponse {
  source: "cake" | "linkedin" | string
  url: string
  text: string
  candidate_name: string
  headline: string
}

export async function fetchResumeFromUrl(url: string): Promise<ResumeFetchResponse> {
  const resp = await fetch("/api/resume/fetch", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url: url.trim() }),
  })
  const data = await resp.json().catch(() => ({}))
  if (!resp.ok) {
    throw new Error(typeof data?.error === "string" && data.error ? data.error : `讀取失敗（HTTP ${resp.status}）`)
  }
  return data as ResumeFetchResponse
}
