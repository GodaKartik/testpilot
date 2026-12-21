import { request } from './api'

export interface AutomationCase {
  case_id: string
  code: string
  title: string
  requirement_code: string
  criterion_codes: string[]
  category: string
  priority: string
  flow: string | null
  fingerprint: string
}

export interface AutomationSuite {
  id: string
  name: string
  cases: AutomationCase[]
  created_at: string
  stale: boolean
}

export interface AutomationRun {
  id: string
  suite_id: string
  status: string
  results: { case_id: string, code: string, status: string, message: string, elapsed_ms: number }[]
  message: string
  created_at: string
  artifacts: string[]
}

export interface AutomationData {
  flows: Record<string, string>
  cases: AutomationCase[]
  suites: AutomationSuite[]
  runs: AutomationRun[]
}

const base = (projectId: string) => `/projects/${projectId}/automation`
export const automationApi = {
  get: (id: string) => request<AutomationData>(base(id)),
  bind: (id: string, caseId: string, flow: string | null) =>
    request<{ flow: string | null }>(`${base(id)}/cases/${caseId}`, { method: 'PUT', body: JSON.stringify({ flow }) }),
  create: (id: string, name: string, case_ids: string[]) =>
    request<AutomationSuite>(`${base(id)}/suites`, { method: 'POST', body: JSON.stringify({ name, case_ids }) }),
  preview: (id: string, suiteId: string) =>
    request<{ suite: AutomationSuite, files: Record<string, string> }>(`${base(id)}/suites/${suiteId}`),
  run: (id: string, suiteId: string) =>
    request<AutomationRun>(`${base(id)}/suites/${suiteId}/run`, { method: 'POST' }),
  download: (id: string, suiteId: string) => `/api${base(id)}/suites/${suiteId}/download`,
  artifact: (id: string, runId: string, file: string) => `/api${base(id)}/runs/${runId}/artifacts/${encodeURIComponent(file)}`,
}
