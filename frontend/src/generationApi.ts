import { request } from './api'

export type Category = 'positive' | 'negative' | 'boundary' | 'other'
export type Priority = 'low' | 'medium' | 'high'
export type CaseStatus = 'draft' | 'approved' | 'excluded'
export interface Criterion { id: string, code: string, statement: string, status: CaseStatus }
export interface Scenario { id: string, code: string, title: string, category: Category, criteria: Criterion[] }
export interface TestCase {
  id: string, scenario_id: string, code: string, title: string, reason: string, steps: string[],
  expected: string, category: Category, priority: Priority, status: CaseStatus, criteria: Criterion[],
}
export type CaseUpdate = Pick<TestCase, 'title' | 'reason' | 'steps' | 'expected' | 'category' | 'priority' | 'status'> & { criterion_ids?: string[] }
export interface Analysis {
  id: string, requirement_id: string, requirement_code: string, revision: number, statement_snapshot: string,
  summary: string, questions: string[], current: boolean,
  run: { id: string, provider: string, version: string, created_at: string },
  criteria: Criterion[], scenarios: Scenario[], cases: TestCase[],
}
const base = (project: string) => `/projects/${project}/test-design`
export const generationApi = {
  list: (project: string) => request<Analysis[]>(base(project)),
  generate: (project: string, regenerate = false) => request<{ generated: number, unchanged: number }>(`${base(project)}/generate${regenerate ? '?regenerate=true' : ''}`, { method: 'POST' }),
  update: (project: string, id: string, data: CaseUpdate) =>
    request<TestCase>(`${base(project)}/cases/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  saveCriterion: (project: string, analysisId: string, id: string | undefined, statement: string, status: CaseStatus) =>
    request<Criterion>(id ? `${base(project)}/criteria/${id}` : `${base(project)}/analyses/${analysisId}/criteria`,
      { method: id ? 'PUT' : 'POST', body: JSON.stringify({ statement, status }) }),
}
