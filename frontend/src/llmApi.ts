import { request } from './api'

export interface LlmSettings {
  provider: 'mock' | 'openai' | 'invalid'
  ready: boolean
  message: string | null
  model: string | null
  timeout_seconds?: number
  max_retries?: number
  max_output_tokens?: number
  prompt_versions?: { test_design: string, failure_analysis: string }
}

export interface LlmUsage {
  id: string
  feature: string
  model: string
  prompt_version: string
  status: string
  attempts: number
  input_tokens: number | null
  output_tokens: number | null
  total_tokens: number | null
  created_at: string
}

export interface LlmUsageReport {
  calls: number
  known_token_calls: number
  input_tokens: number
  output_tokens: number
  total_tokens: number
  recent: LlmUsage[]
}

export const llmApi = {
  settings: () => request<LlmSettings>('/llm/settings'),
  usage: (projectId: string) => request<LlmUsageReport>(`/projects/${projectId}/llm-usage`),
}
