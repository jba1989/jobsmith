export interface ResumeIssue { severity: "high" | "medium" | "low"; area: string; problem: string; fix: string }
export interface ResumeRewrite { original: string; improved: string; why: string }
export interface ResumeAssessment {
  assessment_mode?: "deep" | "fallback" | string; fallback_reason?: string;
  overall_score: number; clarity_score: number; impact_score: number;
  ats_keyword_score: number; localization_score: number; completeness_score: number;
  summary: string; strengths: string[]; issues: ResumeIssue[]; rewrite_examples: ResumeRewrite[];
}
export type SSEEvent =
  | { type: "start"; task_id?: string }
  | { type: "progress"; step: string; message: string }
  | { type: "profile"; data: unknown }
  | { type: "saved_check"; id: number }
  | { type: "assessment"; data: ResumeAssessment }
  | { type: "stopped"; message: string }
  | { type: "done" }
  | { type: "error"; message: string }

// ---- 多 agent 投遞包流程（對應後端 app/models.py）----
export interface ParsedJob {
  title: string; company: string; location?: string | null;
  responsibilities: string[]; required_skills: string[]; nice_to_have: string[];
  min_years?: number | null; tech_stack: string[]; language: string; salary?: string | null;
}
export interface MatchReport {
  score: number; matched: string[]; gaps: string[]; suggestions: string[];
  recommend_proceed: boolean; reason: string;
}
export interface CompanyBrief {
  company: string; size?: string | null; industry?: string | null; funding?: string | null;
  salary_range?: string | null; benefits: string[]; culture_summary?: string | null;
  interview_reviews?: string | null; red_flags: string[]; recent_news: string[];
  sources: string[]; data_limited: boolean; note?: string | null;
}
export interface ResumeHeader {
  name: string; tagline?: string; contact?: string;
}
export interface SkillGroup {
  category: string; items: string[];
}
export interface ExperienceSection {
  company: string; role?: string; period?: string; location?: string;
  summary?: string; bullets: string[];
}
export interface ProjectSection {
  name: string; bullets: string[];
}
export interface TailoredResume {
  summary: string; bullets: string[]; ats_keywords_hit: string[];
  ats_keywords_missing: string[]; notes?: string | null;
  header?: ResumeHeader | null;
  summary_paragraphs?: string[];
  skill_groups?: SkillGroup[];
  experience_sections?: ExperienceSection[];
  projects?: ProjectSection[];
  education?: string[];
}
export interface CoverLetter {
  subject?: string | null; body: string; company_facts_used: string[];
}
export interface InterviewKit {
  technical_questions: string[]; behavioral_questions: string[];
  taiwan_specific_questions: string[]; sample_answers: string[];
  reverse_questions: string[]; company_focus_points: string[]; cautions: string[];
}
export interface CritiqueReport {
  resume_score: number; cover_letter_score: number; interview_score: number;
  overall_pass: boolean; feedback: string[];
}
export type PackageArtifact = "resume" | "cover_letter" | "interview"
export interface GenerationOptions {
  artifactTargets: PackageArtifact[];
  companyResearch: boolean;
  qualityReview: boolean;
}
export interface PipelineState {
  parsed_job?: ParsedJob; match_report?: MatchReport; company_brief?: CompanyBrief;
  tailored_resume?: TailoredResume; cover_letter?: CoverLetter; interview_kit?: InterviewKit;
  critique?: CritiqueReport; approved?: boolean | null; revision_count?: number;
  artifact_targets?: PackageArtifact[];
  company_research_requested?: boolean;
  quality_review?: boolean;
}

// ---- 職缺探索（對應 app/models.py 的 JobPosting / JobMatch）----
export interface JobPosting {
  source: string; title: string; company: string; location?: string | null;
  salary?: string | null; url: string; snippet?: string | null; requirements: string[];
  experience_text?: string | null; min_years?: number | null;
  work_mode?: "remote" | "hybrid" | "onsite" | "unknown";
  work_mode_origin?: "source" | "inferred" | "unknown";
}
export interface SourceCompanyInfo {
  industry?: string;
  description?: string;
  product?: string;
  employees?: string;
  company_url?: string;
}
export interface StructuredJD {
  salary: string;
  benefits: string[];
  work_description: string[];
  requirements: string[];
  nice_to_have: string[];
  work_mode_note: string;
  company_summary: string;
  formatter_mode?: "llm" | "rule";
}
export interface JobDetailData {
  title: string;
  company: string;
  text: string;
  source: string;
  company_info?: SourceCompanyInfo | null;
  structured_jd?: StructuredJD | null;
  cached?: boolean;
}
export interface JobMatch {
  job: JobPosting; fit_score: number; matched: string[]; gaps: string[]; reason: string;
  ranking_mode?: "local" | "ai" | null;
  evidence_level?: "high" | "medium" | "low" | null;
  score_breakdown?: Record<string, number>;
}
// 使用者真實履歷結構（後端 /api/jobs/auto 與 /api/resume/evaluate 的 profile 事件，已排除 raw_text）
export type UserProfile = Record<string, unknown>

export interface ResumeCheckSummary {
  id: number; created_at: string; label: string; resume_label: string;
  candidate_name: string; overall_score: number; assessment_mode: string; fallback_reason: string;
}
export interface ResumeCheckDetail extends ResumeCheckSummary {
  profile?: UserProfile | null; assessment: ResumeAssessment;
}

export interface EditableProfile {
  name: string;
  summary: string;
  skills: string;
  experiences: string;
  education: string;
  years_experience: string;
  preferred_roles: string;
}

// 從職缺列表「產生投遞包」時，帶 JD、履歷及既有 AI 配對結果進 pipeline。
export interface Seed {
  jd: string; profile?: UserProfile | null; match?: JobMatch | null; nonce: number;
}

// 逐節點 agent telemetry（後端 telemetry SSE 事件）
export interface TelemetryEntry {
  node: string; latency_ms: number; calls: number;
  input_tokens: number; output_tokens: number; cost_usd: number;
}

// 個人化偏好（對應後端 user_memory.preferences）
export interface Preferences {
  target_titles?: string[]; seniority?: string; tone?: string; emphasize_skills?: string[];
  preferred_regions?: string[];
  preferred_min_experience_years?: string;
  preferred_max_experience_years?: string;
  preferred_salary_unit?: "monthly" | "annual";
  preferred_min_salary?: string;
  preferred_max_salary?: string;
  preferred_include_unknown_salary?: boolean;
}

// 使用者明確儲存的候選人 Profile；跨 session 只保留清單，不自動設為目前使用。
export interface CandidateProfile {
  id: string;
  label: string;
  profile: UserProfile;
  resumeLabel?: string;
  preferences?: Preferences;
  createdAt: string;
  updatedAt: string;
  saved?: boolean;
}

// 技能缺口市場分析（對應後端 app/agents/skill_gap.py）
export interface SkillCount { skill: string; count: number }
export interface SkillGapReport { top_demand: SkillCount[]; your_gaps: SkillCount[]; have: string[] }

// ---- SSE 事件型別（取代各 view 的 any；對應後端 app/server.py 的串流）----
// /api/jobs/auto：自動找職缺
export type JobsAutoEvent =
  | { type: "start"; task_id?: string }
  | { type: "progress"; step: string; message: string }
  | { type: "profile"; data: UserProfile }
  | { type: "queries"; queries: string[] }
  | { type: "source"; source: string; count: number; blocked: boolean }
  | { type: "all_blocked"; message: string }
  | { type: "rank_start"; total: number; fallback: boolean; mode?: "local" | "ai" }
  | { type: "ranked_batch"; data: JobMatch[] }
  | { type: "skill_gap"; data: SkillGapReport }
  | { type: "company_jobs"; data: JobMatch[] }
  | { type: "linkedin"; url: string }
  | { type: "stopped"; message: string }
  | { type: "error"; message: string }
  | { type: "done" }

// /api/run 與 /api/resume：投遞包多 agent pipeline
export type PipelineEvent =
  | { type: "start"; thread_id: string }
  | { type: "config"; data: Partial<PipelineState> }
  | { type: "node"; node: string; data?: Partial<PipelineState> }
  | { type: "node_error"; node: string; message: string }
  | { type: "profile_warning"; message: string }
  | ({ type: "telemetry" } & TelemetryEntry)
  | { type: "interrupt"; thread_id: string }
  | { type: "stopped"; message: string }
  | { type: "error"; message: string }
  | { type: "done"; package_id?: number }

// 多輪面試模擬（對應後端 app/agents/interview_sim.py 與 app/store/interviews.py）
export interface InterviewQuestion { category: string; question: string }
export interface InterviewUsage {
  input_tokens: number;
  output_tokens: number;
  uncached_input_tokens?: number;
  cache_read_tokens?: number;
  cache_creation_tokens?: number;
  thinking_tokens?: number;
  total_tokens: number;
  cost_usd: number;
  latency_ms: number;
  calls: number;
  backend?: string;
  harness_mode?: string;
}
export interface InterviewPromptSnapshot {
  system_chars: number;
  jd_original_chars: number;
  jd_sent_chars: number;
  question_answer_chars: number;
  context_chars: number;
  profile_raw_chars: number;
  schema_chars: number;
  total_prompt_chars: number;
  system_prompt: string;
  human_prompt: string;
}
export interface InterviewJdCleanMeta {
  original_chars: number;
  cleaned_chars: number;
  saved_pct: number;
  mode: "llm_cheap" | "rule" | "cached" | string;
  clean_usage?: InterviewUsage;
}
export interface InterviewSessionTotals {
  total_input_tokens: number;
  total_output_tokens: number;
  total_uncached_input_tokens?: number;
  total_cache_read_tokens?: number;
  total_tokens: number;
  total_cost_usd: number;
  answered_count: number;
}
export interface AnswerFeedback {
  feedback_mode?: "ai" | "fallback";
  fallback_reason?: string;
  score: number;
  strengths: string[];
  improvements: string[];
  matched_experiences?: string[];
  quantification_guide?: string;
  sample_answer: string;
  usage?: InterviewUsage;
  prompt_snapshot?: InterviewPromptSnapshot;
  session_id?: number;
  session_totals?: InterviewSessionTotals;
  compact_jd_text?: string;
  jd_clean_meta?: InterviewJdCleanMeta;
}
export interface InterviewSummary {
  overall_score: number;
  summary: string;
  advice: string[];
  usage?: InterviewUsage;
  session_id?: number;
  session_totals?: InterviewSessionTotals;
  compact_jd_text?: string;
  jd_clean_meta?: InterviewJdCleanMeta;
}
export interface InterviewTurnRecord {
  question_index: number;
  category: string;
  question: string;
  answer: string;
  score: number;
  feedback: AnswerFeedback;
  usage?: InterviewUsage;
  cumulative_usage?: InterviewUsage;
  prompt_snapshot?: InterviewPromptSnapshot;
  attempts?: number;
  answered_at?: string;
}
export interface InterviewSessionSummary {
  id: number;
  created_at: string;
  updated_at: string;
  title: string;
  status: "in_progress" | "completed" | string;
  backend: string;
  candidate_name: string;
  question_count: number;
  answered_count: number;
  overall_score: number | null;
  total_input_tokens: number;
  total_output_tokens: number;
  total_uncached_input_tokens?: number;
  total_cache_read_tokens?: number;
  total_tokens: number;
  total_cost_usd: number;
}
export interface InterviewSessionDetail extends InterviewSessionSummary {
  jd_text: string;
  compact_jd_text?: string;
  jd_clean_meta?: InterviewJdCleanMeta | null;
  profile: UserProfile | null;
  questions: InterviewQuestion[];
  turns: InterviewTurnRecord[];
  summary: InterviewSummary | null;
  start_usage?: InterviewUsage | null;
  summary_usage?: InterviewUsage | null;
}

// 與 AI 討論修改履歷/求職信時，後端回傳的修訂（對應 /api/pipeline/chat 的 updated）
export interface RefineUpdate { summary?: string; bullets?: string[]; subject?: string; body?: string }

// 投遞包可編輯欄位（履歷 summary/bullets、求職信 subject/body；bullets 以換行分隔）
export interface EditablePackage {
  resumeSummary: string;
  resumeBullets: string;
  coverSubject: string;
  coverBody: string;
}

export interface ContributionStory {
  summary: string;
  hooks: string[];
  qa: string;
}

export interface Contribution {
  id: number;
  created_at: string;
  updated_at: string;
  company: string;
  role: string;
  project: string;
  value: number;
  senior_story: boolean;
  title: string;
  impact: string;
  categories: string[];
  skills: string[];
  issue_url: string;
  story: ContributionStory | null;
}

export interface InboxJob {
  id: number;
  created_at: string;
  updated_at: string;
  source?: string;
  source_url?: string;
  source_note?: string;
  title: string;
  company: string;
  opened_at: string;
  location: string;
  remote_policy: "Remote" | "Hybrid" | "On-site" | "Unknown" | string;
  salary: string;
  priority: "High" | "Medium" | "Low" | string;
  application_status: string;
  jd_url: string;
  skill_match: number | null;
  experience_match: number | null;
  target_career_path: string[];
  career_capital: string[];
  transferable_experience: string;
  experience_gap: string;
  knowledge_gap: string;
  career_increment: string;
  jd_text: string;
  company_summary: string;
  company_brief?: CompanyBrief | null;
}
