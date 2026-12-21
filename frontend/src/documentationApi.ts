import { request } from './api'
import type { CoverageCounts } from './qualityAnalyticsApi'

export type DocumentFormat = 'pdf' | 'xlsx' | 'csv' | 'md'
export interface DocumentSummary {
  id: string, title: string, created_at: string, requirement_count: number, case_count: number
}
export interface DocumentExecution {
  run_id: string, suite_name: string, status: string, created_at: string, matches_current: boolean, elapsed_ms: number,
  analysis: { provider: string, version: string, cause: string, summary: string, suggested_checks: string[] } | null
}
export interface DocumentCase {
  code: string, title: string, reason: string, steps: string[], expected: string, category: string,
  priority: string, scenario_code: string, criterion_codes: string[], executions: DocumentExecution[]
}
export interface DocumentRequirement {
  code: string, statement: string, source_text: string, source_location: string, document_id: string, filename: string,
  criteria: { code: string, statement: string, status: string }[],
  scenarios: { code: string, title: string, category: string, criterion_codes: string[] }[], cases: DocumentCase[]
}
export interface TestDocument extends DocumentSummary {
  snapshot: { project_name: string, project_description: string, requirement_counts: CoverageCounts,
    criterion_counts: CoverageCounts, case_counts: CoverageCounts, requirements: DocumentRequirement[] }
}
const base = (project: string) => `/projects/${project}/test-documents`
export const documentationApi = {
  list: (project: string) => request<DocumentSummary[]>(base(project)),
  get: (project: string, id: string) => request<TestDocument>(`${base(project)}/${id}`),
  generate: (project: string, title: string) => request<TestDocument>(base(project),
    { method: 'POST', body: JSON.stringify({ title }) }),
  download: (project: string, id: string, format: DocumentFormat) => `/api${base(project)}/${id}/export/${format}`,
}
