import test from "node:test"
import assert from "node:assert/strict"

import {
  JobDetailFetchError,
  clearJobDetailCaches,
  fetchCompanyResearch,
  fetchJobDetail,
  getCachedJobDetail,
} from "../src/lib/jobDetails.ts"

test("fetchJobDetail caches results and shares company_info across jobs of same company", async () => {
  clearJobDetailCaches()
  let calls = 0
  const fakeFetch = async (_url, init) => {
    calls += 1
    const body = JSON.parse(init.body)
    return new Response(JSON.stringify({
      title: body.url.includes("1") ? "AI Engineer" : "Backend Engineer",
      company: "Acme Corp",
      text: "Detailed job description",
      source: "104",
      company_info: body.url.includes("1")
        ? { industry: "SaaS", description: "Enterprise AI tools" }
        : null,
      cached: false,
    }), { status: 200 })
  }

  const d1 = await fetchJobDetail({ url: "https://www.104.com.tw/job/1", company: "Acme Corp" }, fakeFetch)
  assert.equal(d1.company_info?.industry, "SaaS")
  assert.ok(getCachedJobDetail("https://www.104.com.tw/job/1"))

  // Second call for same URL hits memory cache
  const d1Again = await fetchJobDetail({ url: "https://www.104.com.tw/job/1", company: "Acme Corp" }, fakeFetch)
  assert.equal(d1Again.title, "AI Engineer")
  assert.equal(calls, 1)

  // Different job from same company inherits cached company_info
  const d2 = await fetchJobDetail({ url: "https://www.104.com.tw/job/2", company: "acme corp" }, fakeFetch)
  assert.equal(d2.company_info?.industry, "SaaS")
  assert.equal(calls, 2)
})

test("fetchJobDetail limits concurrent fetches to at most 2", async () => {
  clearJobDetailCaches()
  let current = 0
  let maxSeen = 0

  const slowFetch = async (url, init) => {
    current += 1
    maxSeen = Math.max(maxSeen, current)
    await new Promise((r) => setTimeout(r, 25))
    current -= 1
    const body = JSON.parse(init.body)
    return new Response(JSON.stringify({
      title: body.url,
      company: "Comp",
      text: "JD text",
      source: "104",
    }), { status: 200 })
  }

  await Promise.all([
    fetchJobDetail({ url: "https://example.com/1", company: "A" }, slowFetch),
    fetchJobDetail({ url: "https://example.com/2", company: "B" }, slowFetch),
    fetchJobDetail({ url: "https://example.com/3", company: "C" }, slowFetch),
    fetchJobDetail({ url: "https://example.com/4", company: "D" }, slowFetch),
  ])

  assert.equal(maxSeen, 2)
})

test("fetchJobDetail surfaces rate_limited flag on 429", async () => {
  clearJobDetailCaches()
  const rateLimitedFetch = async () => new Response(
    JSON.stringify({ error: "來源網站暫時限制讀取", rate_limited: true }),
    { status: 429 },
  )

  await assert.rejects(
    () => fetchJobDetail({ url: "https://www.104.com.tw/job/999", company: "X" }, rateLimitedFetch),
    (err) => err instanceof JobDetailFetchError && err.rateLimited === true && err.message.includes("限制讀取"),
  )
})

test("fetchCompanyResearch caches non-limited briefs and skips limited ones", async () => {
  clearJobDetailCaches()
  let calls = 0
  const fakeFetch = async (_url, init) => {
    calls += 1
    const body = JSON.parse(init.body)
    return new Response(JSON.stringify({
      brief: {
        company: body.company,
        industry: "AI",
        benefits: [],
        red_flags: [],
        recent_news: [],
        sources: [],
        data_limited: body.company === "LimitedCo",
      },
    }), { status: 200 })
  }

  await fetchCompanyResearch("GoodCo", fakeFetch)
  await fetchCompanyResearch("goodco", fakeFetch)
  assert.equal(calls, 1)

  await fetchCompanyResearch("LimitedCo", fakeFetch)
  await fetchCompanyResearch("LimitedCo", fakeFetch)
  assert.equal(calls, 3)
})
