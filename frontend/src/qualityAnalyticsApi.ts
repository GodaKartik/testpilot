import { request } from './api'

export interface CaseCoverage { id: string, code: string, title: string, status: string | null, run_id: string | null }
export interface CoverageGroup {
  id: string, code: string, statement: string, designed: boolean, executed: boolean,
  outcome: 'pass' | 'fail' | 'skip' | 'partial' | 'not_run' | 'uncovered', cases: CaseCoverage[]
}
export interface CoverageCounts {
  total: number, designed: number, executed: number, passed: number, failed: number,
  skipped: number, partial: number, not_run: number, uncovered: number
}
export interface CoverageReport {
  requirements: (CoverageGroup & { criteria: CoverageGroup[] })[]
  requirement_counts: CoverageCounts, criterion_counts: CoverageCounts, case_counts: CoverageCounts
}
export interface AnalyzedCase {
  case_id: string, code: string, requirement_code: string, criterion_codes: string[],
  cause: string, summary: string, evidence: string, suggested_checks: string[]
}
export interface FailureAnalysis {
  id: string, run_id: string, suite_name: string, provider: string, version: string,
  items: AnalyzedCase[], created_at: string
}
export interface FailureWorkspace {
  analyses: FailureAnalysis[], failed_runs: { id: string, suite_name: string, failed_count: number, created_at: string }[]
}
export const qualityAnalyticsApi = {
  coverage: (id: string) => request<CoverageReport>(`/projects/${id}/coverage`),
  csv: (id: string) => `/api/projects/${id}/coverage/csv`,
  failures: (id: string) => request<FailureWorkspace>(`/projects/${id}/failure-analysis`),
  analyze: (id: string, run: string) => request<FailureAnalysis>(
    `/projects/${id}/runs/${run}/failure-analysis`, { method: 'POST' }),
}
