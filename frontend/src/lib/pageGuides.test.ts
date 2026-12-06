import { PAGE_GUIDES, getPageGuide } from "./pageGuides.ts"
import { TAB_PATHS, type Tab } from "./router.ts"

function assert(condition: unknown, message: string) {
  if (!condition) throw new Error(message)
}

const allTabs = Object.keys(TAB_PATHS) as Tab[]
const aiPages = new Set<Tab>(["search", "pipeline", "interview", "resume"])
const forbiddenTechnicalTokens = [
  "/api/",
  "localStorage",
  "SQLite",
  "raw_text",
  "fit_score",
  "recommend_proceed",
  "has_artifacts",
  "activeProfile",
  "select_relevant_contributions",
  "matchContributionForBullet",
]

for (const tab of allTabs) {
  const guide = getPageGuide(tab)
  assert(Boolean(guide), `missing guide for tab: ${tab}`)
  assert(guide.id === tab, `guide.id mismatch for ${tab}`)
  assert(guide.route === TAB_PATHS[tab], `route mismatch for ${tab}`)
  assert(guide.steps.length >= 2, `steps missing for ${tab}`)
  assert(guide.flow.length >= 2, `flow missing for ${tab}`)
  assert(guide.flow.every((item) => item.bullets.length >= 1), `flow bullets missing for ${tab}`)
  assert(guide.rules.length >= 1, `rules missing for ${tab}`)
  assert(guide.aiUsage.summary.trim().length > 0, `aiUsage.summary missing for ${tab}`)

  if (aiPages.has(tab)) {
    assert(guide.aiUsage.usesAi === true, `${tab} should mark usesAi=true`)
    assert(guide.aiUsage.prompts.length >= 1, `${tab} should describe AI prompts`)
  } else {
    assert(guide.aiUsage.usesAi === false, `${tab} should mark usesAi=false`)
  }

  for (const rel of guide.relations) {
    assert(rel.id in PAGE_GUIDES, `invalid relation tab ${rel.id} in ${tab}`)
  }

  const allText = [
    guide.summary,
    guide.whenToUse,
    ...guide.steps,
    ...guide.flow.flatMap((f) => [f.node, ...f.bullets]),
    guide.aiUsage.summary,
    ...guide.aiUsage.prompts.flatMap((p) => [p.agentName, ...p.promptBullets, ...p.criteriaBullets]),
    ...guide.rules.flatMap((r) => [r.label, r.value]),
  ].join("\n")

  for (const token of forbiddenTechnicalTokens) {
    assert(!allText.includes(token), `guide ${tab} should not expose technical token: ${token}`)
  }
}
