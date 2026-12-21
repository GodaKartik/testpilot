import { useEffect, useState } from 'react'
import { llmApi } from './llmApi'
import type { LlmSettings, LlmUsageReport } from './llmApi'
import './llmWorkspace.css'

export default function LlmWorkspace({ projectId, refreshKey, onSettings }: {
  projectId: string, refreshKey: number, onSettings: (settings: LlmSettings | undefined) => void,
}) {
  const [settings, setSettings] = useState<LlmSettings>()
  const [usage, setUsage] = useState<LlmUsageReport>()
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)

  useEffect(() => {
    let active = true
    setError('')
    Promise.all([llmApi.settings(), llmApi.usage(projectId)]).then(([nextSettings, nextUsage]) => {
      if (!active) return
      setSettings(nextSettings); onSettings(nextSettings); setUsage(nextUsage)
    }).catch((err: unknown) => {
      if (!active) return
      onSettings(undefined); setSettings(undefined); setUsage(undefined)
      setError(err instanceof Error ? err.message : 'Could not load provider settings.')
    })
    return () => { active = false }
  }, [projectId, refreshKey, reload, onSettings])

  return <section className="panel llm-workspace">
    <div className="panel-heading"><div><span className="eyebrow">GENERATION SETTINGS</span><h2>LLM provider and usage</h2>
      <p>View the active provider and recorded project usage.</p></div>
      <button className="secondary" onClick={() => setReload(n => n + 1)}>Refresh</button>
    </div>
    <div className="llm-body">
      {error && <div className="error-banner" role="alert">{error}</div>}
      {!settings && !error && <p className="muted">Loading provider settings…</p>}
      {settings && <>
        <div className="llm-status"><strong>{settings.provider === 'mock' ? 'Local mock' : settings.provider === 'openai' ? 'OpenAI' : 'Invalid configuration'}</strong>
          <span className="mock-badge">{settings.ready ? 'Ready' : 'Unavailable'}</span></div>
        {settings.message && <p className="error" role="alert">{settings.message}</p>}
        {settings.provider === 'mock' && <p className="muted">Generation runs locally without an API key or paid service.</p>}
        {settings.provider === 'openai' && <p className="muted">Model · {settings.model || 'Not configured'}. Requests send requirement or failure details to OpenAI and may incur charges. Configure the provider through backend environment variables.</p>}
        {settings.prompt_versions && <p className="muted">Prompt versions · Design {settings.prompt_versions.test_design} · Failure analysis {settings.prompt_versions.failure_analysis}</p>}
      </>}
      {usage && <>
        <div className="llm-usage"><strong>{usage.calls}</strong> recorded OpenAI requests · <strong>{usage.total_tokens.toLocaleString()}</strong> reported tokens
          {usage.calls > usage.known_token_calls && <span> · {usage.calls - usage.known_token_calls} without token counts</span>}</div>
        {usage.recent.length > 0 && <details><summary>Recent requests</summary>
          <div className="llm-table"><table><thead><tr><th>Time</th><th>Feature</th><th>Model</th><th>Status</th><th>Attempts</th><th>Tokens</th></tr></thead>
            <tbody>{usage.recent.map(record => <tr key={record.id}><td>{new Date(record.created_at).toLocaleString()}</td>
              <td>{record.feature.replace('_', ' ')}</td><td>{record.model}</td><td>{record.status}</td>
              <td>{record.attempts}</td><td>{record.total_tokens ?? 'Unknown'}</td></tr>)}</tbody></table></div>
        </details>}
      </>}
    </div>
  </section>
}
