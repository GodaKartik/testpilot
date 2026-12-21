import { request } from './api'
import type { CaseStatus } from './generationApi'

export interface TraceScenario { id: string, code: string, title: string }
export interface TraceExecution { id: string, suite_name: string, status: string, created_at: string }
export interface TraceCase extends TraceScenario {
  status: CaseStatus, priority: string, scenario_id: string, executions: TraceExecution[]
}
export interface TraceCriterion {
  id: string, code: string, statement: string, status: CaseStatus, scenarios: TraceScenario[], cases: TraceCase[],
}
export interface TraceRequirement {
  id: string, code: string, statement: string, status: string, source_text: string,
  source_location: string, document_id: string, filename: string, criteria: TraceCriterion[],
}
export interface TraceMatrix {
  summary: { approved_requirements: number, covered_requirements: number, active_criteria: number,
    covered_criteria: number, approved_cases: number, draft_cases: number },
  requirements: TraceRequirement[],
}
export const traceabilityApi = {
  get: (project: string) => request<TraceMatrix>(`/projects/${project}/traceability`),
  csv: (project: string) => `/api/projects/${project}/traceability/csv`,
}
