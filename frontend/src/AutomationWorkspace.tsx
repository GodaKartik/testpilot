import { useEffect, useState } from 'react'
import { automationApi } from './automationApi'
import type { AutomationData } from './automationApi'
import type { WorkspaceFocus } from './ProjectQualityWorkspace'
import './automation.css'

export default function AutomationWorkspace({ projectId, refreshKey, onExecuted, onOpen }: {
  projectId: string, refreshKey: number, onExecuted: () => void, onOpen: (focus: WorkspaceFocus) => void,
}) {
  const [data, setData] = useState<AutomationData>()
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [selected, setSelected] = useState<string[]>([])
  const [name, setName] = useState('Demo regression')
  const [preview, setPreview] = useState<{ id: string, files: Record<string, string> }>()
  const [file, setFile] = useState('suite.robot')

  async function load() {
    setLoading(true); setError('')
    try {
      const next = await automationApi.get(projectId)
      setData(next)
      setSelected(current => current.filter(id => next.cases.some(c => c.case_id === id && c.flow)))
    } catch (err) { setError(err instanceof Error ? err.message : 'Could not load automation.') }
    finally { setLoading(false) }
  }
  useEffect(() => { setData(undefined); setPreview(undefined); setSelected([]); void load() }, [projectId, refreshKey])

  async function perform(action: string, operation: () => Promise<void>) {
    setBusy(action); setError('')
    try { await operation(); await load() }
    catch (err) { setError(err instanceof Error ? err.message : 'Automation action failed.') }
    finally { setBusy('') }
  }
  function bind(caseId: string, flow: string) {
    void perform('Saving mapping', async () => { await automationApi.bind(projectId, caseId, flow || null) })
  }
  function create() {
    void perform('Generating suite', async () => {
      const suite = await automationApi.create(projectId, name, selected)
      const result = await automationApi.preview(projectId, suite.id)
      setPreview({ id: suite.id, files: result.files }); setFile('suite.robot'); setSelected([])
    })
  }
  function showPreview(id: string) {
    void perform('Loading suite', async () => {
      const result = await automationApi.preview(projectId, id)
      setPreview({ id, files: result.files }); setFile('suite.robot')
    })
  }
  function toggle(id: string) {
    setSelected(current => current.includes(id) ? current.filter(item => item !== id) : [...current, id])
  }
  return <section className="panel automation-workspace">
    <div className="panel-heading"><div><span className="eyebrow">AUTOMATION</span><h2>Robot Framework execution</h2>
      <p>Map approved cases to the local task board, generate suites and run them in Chrome.</p></div>
      <a className="secondary csv-link" href="/api/demo" target="_blank" rel="noreferrer">Open demo app ↗</a>
    </div>
    <div className="automation-body">
      {error && <div className="error-banner" role="alert">{error} <button onClick={() => void load()}>Reload</button></div>}
      {busy && <p className="automation-progress" role="status">{busy}… {busy === 'Running suite' && 'This can take up to 3 minutes.'}</p>}
      {loading && !data ? <p className="muted">Loading automation…</p> : data && <>
        <h3>Case mappings</h3>
        <p className="muted">Choose the demo behavior that matches each approved case. Review the mapping before generating a suite.</p>
        {data.cases.length === 0 ? <div className="empty"><strong>No approved cases</strong><p>Approve a case in the test design section first.</p></div> :
          <div className="table-wrap"><table className="automation-table"><thead><tr><th>Select</th><th>Approved case</th><th>Demo behavior</th></tr></thead>
            <tbody>{data.cases.map(c => <tr key={c.case_id}>
              <td><input type="checkbox" aria-label={`Select ${c.code}`} disabled={!c.flow || !!busy}
                checked={selected.includes(c.case_id)} onChange={() => toggle(c.case_id)}/></td>
              <td><strong>{c.code}</strong><div>{c.title}</div><small>{c.requirement_code} · {c.criterion_codes.join(', ')}</small></td>
              <td><select aria-label={`Demo behavior for ${c.code}`} value={c.flow ?? ''} disabled={!!busy}
                onChange={e => bind(c.case_id, e.target.value)}>
                <option value="">Choose behavior</option>
                {Object.entries(data.flows).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select></td>
            </tr>)}</tbody></table></div>}
        <div className="automation-create"><label>Suite name<input value={name} maxLength={120} onChange={e => setName(e.target.value)}/></label>
          <button className="primary" disabled={!!busy || !name.trim() || !selected.length} onClick={create}>Generate suite</button></div>
        <h3>Generated suites</h3>
        {data.suites.length === 0 ? <p className="muted">Generated suites will appear here.</p> :
          <div className="automation-list">{data.suites.map(s => <div className="automation-item" key={s.id}>
            <div><strong>{s.name}</strong><small>{s.cases.length} cases · {new Date(s.created_at).toLocaleString()}</small>
              {s.stale && <span className="badge review-excluded">Outdated</span>}</div>
            <div className="automation-actions">
              <button className="secondary" disabled={!!busy} onClick={() => showPreview(s.id)}>Preview</button>
              <a className="secondary csv-link" href={automationApi.download(projectId, s.id)} download>ZIP</a>
              <button className="primary" disabled={!!busy || s.stale}
                onClick={() => void perform('Running suite', async () => {
                  await automationApi.run(projectId, s.id); onExecuted()
                })}>Run</button>
            </div>
          </div>)}</div>}
        {preview && <div className="automation-preview"><div className="automation-actions">
          {Object.keys(preview.files).map(f => <button key={f} className={f === file ? 'primary' : 'secondary'} onClick={() => setFile(f)}>{f}</button>)}
          <button className="secondary" onClick={() => setPreview(undefined)}>Close</button></div>
          <pre>{preview.files[file]}</pre></div>}
        <h3>Execution history</h3>
        {data.runs.length === 0 ? <p className="muted">Run a generated suite to collect real results.</p> :
          <div className="automation-list">{data.runs.map(run => <div className="automation-item run-item"
            key={run.id} id={`execution-${run.id}`}>
            <div><strong>{data.suites.find(s => s.id === run.suite_id)?.name ?? 'Suite'}</strong>
              <small>{new Date(run.created_at).toLocaleString()} · {run.status}</small>
              {run.message && <p role="alert">{run.message}</p>}
              {run.results.map(r => <div className="run-result" key={r.case_id}>
                <span className={`result-status result-${r.status.toLowerCase()}`}>{r.status}</span>{' '}
                <button className="text-button" onClick={() => onOpen({ type: 'case', id: r.case_id })}>{r.code}</button> · {r.elapsed_ms} ms
                {r.message && <small>{r.message}</small>}
              </div>)}
            </div>
            <div className="automation-actions">{run.artifacts.map(f =>
              <a key={f} className="secondary csv-link" href={automationApi.artifact(projectId, run.id, f)}
                target="_blank" rel="noreferrer">{f}</a>)}</div>
          </div>)}</div>}
      </>}
    </div>
  </section>
}
