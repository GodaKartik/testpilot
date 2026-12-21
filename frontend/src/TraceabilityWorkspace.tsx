import { useEffect, useMemo, useState } from 'react'
import { traceabilityApi } from './traceabilityApi'
import type { TraceMatrix } from './traceabilityApi'
import type { WorkspaceFocus } from './ProjectQualityWorkspace'
import './traceability.css'

export default function TraceabilityWorkspace({ projectId, refreshKey, onOpen }: {
  projectId: string, refreshKey: number, onOpen: (focus: WorkspaceFocus) => void,
}) {
  const [matrix, setMatrix] = useState<TraceMatrix>()
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [uncovered, setUncovered] = useState(false)
  async function load() {
    setLoading(true); setError('')
    try { setMatrix(await traceabilityApi.get(projectId)) }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not load traceability.') }
    finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [projectId, refreshKey])
  const rows = useMemo(() => (matrix?.requirements ?? []).filter(req => {
    const matches = `${req.code} ${req.statement} ${req.criteria.map(c => `${c.code} ${c.cases.map(t => t.code).join(' ')}`).join(' ')}`
      .toLowerCase().includes(search.toLowerCase())
    const covered = req.criteria.some(c => c.status !== 'excluded' && c.cases.some(t => t.status === 'approved'))
    return matches && (!uncovered || (req.status === 'approved' && !covered))
  }), [matrix, search, uncovered])
  const summary = matrix?.summary
  return <section className="panel traceability">
    <div className="panel-heading"><div><span className="eyebrow">TRACEABILITY</span><h2>Requirement traceability matrix</h2>
      <p>Follow requirements through criteria, scenarios and reviewed cases.</p></div>
      <a className="secondary csv-link" href={traceabilityApi.csv(projectId)} download>Export CSV</a>
    </div>
    <div className="trace-body">
      {error && <div className="error-banner" role="alert">{error} <button onClick={() => void load()}>Reload</button></div>}
      {loading ? <p className="muted">Loading traceability…</p> : summary && <>
        <div className="trace-metrics">
          <div><small>Requirements covered</small><strong>{summary.covered_requirements} / {summary.approved_requirements}</strong></div>
          <div><small>Criteria covered</small><strong>{summary.covered_criteria} / {summary.active_criteria}</strong></div>
          <div><small>Approved cases</small><strong>{summary.approved_cases}</strong></div>
          <div><small>Draft cases</small><strong>{summary.draft_cases}</strong></div>
        </div>
        <p className="muted">Coverage counts approved requirements and non-excluded criteria linked to at least one approved case.</p>
        <div className="trace-filters"><label>Search<input value={search} placeholder="Requirement, criterion or case ID" onChange={e => setSearch(e.target.value)}/></label>
          <label className="history-toggle"><input type="checkbox" checked={uncovered} onChange={e => setUncovered(e.target.checked)}/> Uncovered requirements only</label></div>
        {rows.length === 0 ? <div className="empty"><strong>No matching requirements</strong><p>Upload and review requirements to populate the matrix.</p></div> :
          <div className="table-wrap"><table className="trace-table"><thead><tr><th>Requirement / source</th><th>Acceptance criterion</th><th>Scenarios</th><th>Test cases</th></tr></thead>
            <tbody>{rows.flatMap(req => (req.criteria.length ? req.criteria : [null]).map((criterion, i) =>
              <tr key={`${req.id}-${i}`}>
                <td><button className="text-button" onClick={() => onOpen({ type: 'requirement', id: req.id })}>{req.code}</button>
                  <div>{req.statement}</div><small>{req.filename} · {req.source_location} · {req.status}</small></td>
                <td>{criterion ? <><button className="text-button" onClick={() => onOpen({ type: 'criterion', id: criterion.id })}>{criterion.code}</button>
                  <div>{criterion.statement}</div><small>{criterion.status}</small></> : <small>No criterion</small>}</td>
                <td>{criterion?.scenarios.length ? criterion.scenarios.map(s => <div key={s.id}>{s.code}</div>) : <small>—</small>}</td>
                <td>{criterion?.cases.length ? criterion.cases.map(c => <div key={c.id}>
                  <button className="text-button" onClick={() => onOpen({ type: 'case', id: c.id })}>{c.code}</button>
                  <span className={`badge review-${c.status}`}>{c.status}</span>
                  {c.executions.map(e => <a className="trace-execution" href={`#execution-${e.id}`} key={e.id}
                    title={e.suite_name}>{e.status} · {e.suite_name}</a>)}</div>) : <small>No linked case</small>}</td>
              </tr>))}</tbody></table></div>}
      </>}
    </div>
  </section>
}
