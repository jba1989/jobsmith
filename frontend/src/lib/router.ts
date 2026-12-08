export type Tab =
  | "search"
  | "searches"
  | "inbox"
  | "resume"
  | "resumeChecks"
  | "pipeline"
  | "interview"
  | "history"
  | "contributions"
  | "settings"

export const DEFAULT_TAB: Tab = "search"

export const TAB_PATHS: Record<Tab, string> = {
  search: "/search",
  searches: "/searches",
  inbox: "/inbox",
  history: "/history",
  pipeline: "/pipeline",
  interview: "/interview",
  contributions: "/contributions",
  resume: "/resume",
  resumeChecks: "/resume-checks",
  settings: "/settings",
}

const PATH_TO_TAB: Record<string, Tab> = Object.fromEntries(
  (Object.entries(TAB_PATHS) as [Tab, string][]).map(([tab, path]) => [path, tab]),
)

/** Parse a browser pathname into a known Tab, or null if unmatched. */
export function parseTabFromPath(pathname: string): Tab | null {
  const normalized = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname
  if (normalized === "/") return DEFAULT_TAB
  if (normalized === "/notion-jobs") return "inbox"
  return PATH_TO_TAB[normalized] ?? null
}

/** Return the canonical URL path for a given Tab. */
export function pathForTab(tab: Tab): string {
  return TAB_PATHS[tab]
}
