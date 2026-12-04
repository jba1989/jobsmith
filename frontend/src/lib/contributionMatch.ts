import type { Contribution } from "../types"

function extractTokens(text: string): string[] {
  const lower = text.toLowerCase()
  const tokens = new Set<string>()

  // 英文/技術關鍵字與數字指標（含百分比、小數、千分位）
  const asciiMatches = lower.match(/[a-z0-9+#._-]{2,}|[0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?%?/g) || []
  for (const t of asciiMatches) {
    const cleaned = t.replace(/^[-_.]+|[-_.]+$/g, "")
    if (cleaned.length >= 2 || /\d/.test(cleaned)) {
      tokens.add(cleaned)
    }
  }

  // 中文詞組（擷取 2–4 字連續片語以比對核心技術名詞，如「電子表單」「兩階段查詢」）
  const cjkChunks = lower.match(/[\u4e00-\u9fff]{2,}/g) || []
  for (const chunk of cjkChunks) {
    if (chunk.length <= 4) {
      tokens.add(chunk)
    } else {
      for (let i = 0; i <= chunk.length - 3; i++) {
        tokens.add(chunk.slice(i, i + 3))
      }
    }
  }

  return Array.from(tokens)
}

export function matchContributionForBullet(
  bullet: string,
  contributions: Contribution[],
): Contribution | null {
  const hay = bullet.toLowerCase()
  if (!hay.trim() || contributions.length === 0) return null

  let best: Contribution | null = null
  let bestScore = 0

  for (const item of contributions) {
    let score = 0
    if (item.company && hay.includes(item.company.toLowerCase())) {
      score += 4
    }
    if (item.project && hay.includes(item.project.toLowerCase())) {
      score += 3
    }

    const titleTokens = extractTokens(item.title)
    for (const tok of titleTokens) {
      if (hay.includes(tok)) {
        score += /\d/.test(tok) ? 5 : 3
      }
    }

    const impactTokens = extractTokens(item.impact || "")
    let impactHits = 0
    for (const tok of impactTokens) {
      if (hay.includes(tok)) {
        impactHits += /\d/.test(tok) ? 4 : 2
        if (impactHits >= 16) break
      }
    }
    score += impactHits

    for (const skill of item.skills || []) {
      if (skill.trim() && hay.includes(skill.toLowerCase())) {
        score += 2
      }
    }

    // 優先選擇有 Senior 故事且價值較高的項目
    if (item.senior_story && item.story) score += 2
    score += Math.min(item.value, 5) * 0.2

    if (score > bestScore) {
      bestScore = score
      best = item
    }
  }

  return bestScore >= 10 ? best : null
}
