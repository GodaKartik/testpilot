import { useEffect, useState } from 'react'
import { qualityAnalyticsApi } from './qualityAnalyticsApi'
import type { CoverageCounts, CoverageReport, FailureWorkspace as FailureData } from './qualityAnalyticsApi'
import type { WorkspaceFocus } from './ProjectQualityWorkspace'
import type { LlmSettings } from './llmApi'
import './qualityAnalytics.css'

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : 'Could not load quality analytics.'
}

function CoverageCard({ title, counts }: { title: string, counts: CoverageCounts }) {
  const percentage = counts.total ? Math.round(counts.executed / counts.total * 100) : 0
  return <div className="coverage-card">
    <small>{title}</small><strong>{counts.executed} <span>/ {counts.total}</span></strong>
    <progress value={counts.executed} max={counts.total || 1} aria-label={`${title} execution coverage`}/>
    <div><span>{percentage}% exercised</span><span>{counts.designed} designed</span></div>
    <p>{counts.passed} pass · {counts.failed} fail · {counts.partial} partial · {counts.skipped} skipped</p>
  </div>
}

export default function QualityAnalyticsWorkspace({ projectId, refreshKey, onOpen, llm, onLlmActivity }: {
  projectId: string, refreshKey: number, onOpen: (focus: WorkspaceFocus) => void,
  llm?: LlmSettings, onLlmActivity: () => void,
}) {
  const [report, setReport] = useState<CoverageReport>()
  const [failures, setFailures] = useState<FailureData>()
  const [coverageError, setCoverageError] = useState('')
  const [failureError, setFailureError] = useState('')
  const [selectedRun, setSelectedRun] = useState('')
  const [analyzing, setAnalyzing] = useState(false)
  const [uncoveredOnly, setUncoveredOnly] = useState(false)

  async function loadCoverage() {
    setCoverageError('')
    try { setReport(await qualityAnalyticsApi.coverage(projectId)) }
    catch (error) { setCoverageError(errorMessage(error)) }
  }
  async function loadFailures() {
    setFailureError('')
    try {
      const next = await qualityAnalyticsApi.failures(projectId)
      setFailures(next)
      setSelectedRun(current => next.failed_runs.some(r => r.id === current) ? current : next.failed_runs[0]?.id ?? '')
    } catch (error) { setFailureError(errorMessage(error)) }
  }
  useEffect(() => {
    setReport(undefined); setFailures(undefined); setSelectedRun('')
    void loadCoverage(); void loadFailures()
  }, [projectId, refreshKey])

  async function analyze() {
    if (!selectedRun) return
    setAnalyzing(true); setFailureError('')
    try {
      const result = await qualityAnalyticsApi.analyze(projectId, selectedRun)
      setFailures(current => current && { ...current, analyses: [result, ...current.analyses] })
    } catch (error) { setFailureError(errorMessage(error)) }
    finally { setAnalyzing(false); onLlmActivity() }
  }
  const requirements = report?.requirements.filter(r => !uncoveredOnly || !r.executed) ?? []
  return <>
    <section className="panel quality-analytics">
      <div className="panel-heading"><div><span className="eyebrow">COVERAGE</span><h2>Quality coverage</h2>
        <p>Review design coverage and the latest matching execution results.</p></div>
        <a className="secondary csv-link" href={qualityAnalyticsApi.csv(projectId)} download>Export CSV</a>
      </div>
      <div className="analytics-body">
        {coverageError && <div className="error-banner" role="alert">{coverageError} <button onClick={() => void loadCoverage()}>Reload</button></div>}
        {!report && !coverageError && <p className="muted">Loading coverage…</p>}
        {report && <>
          <div className="coverage-cards">
            <CoverageCard title="Requirements exercised" counts={report.requirement_counts}/>
            <CoverageCard title="Criteria exercised" counts={report.criterion_counts}/>
            <CoverageCard title="Cases exercised" counts={report.case_counts}/>
          </div>
          <p className="muted">A group is exercised when a current linked case has a PASS or FAIL result. Passing groups have all linked cases passing. Results from changed cases are excluded.</p>
          <label className="history-toggle coverage-filter"><input type="checkbox" checked={uncoveredOnly}
            onChange={e => setUncoveredOnly(e.target.checked)}/> Show unexercised requirements only</label>
          {requirements.length === 0 ? <div className="empty"><strong>No matching requirements</strong><p>Approve requirements and cases to populate coverage.</p></div> :
            <div className="coverage-list">{requirements.map(req => <details key={req.id} className="coverage-row">
              <summary><span><strong>{req.code}</strong> · {req.statement}</span><span className={`coverage-badge coverage-${req.outcome}`}>{req.outcome.replace('_', ' ')}</span></summary>
              <div className="coverage-detail">
                <button className="text-button" onClick={() => onOpen({ type: 'requirement', id: req.id })}>Review requirement</button>
                {req.criteria.length === 0 && <p className="muted">No active criteria.</p>}
                {req.criteria.map(ac => <div className="coverage-criterion" key={ac.id}>
                  <div><button className="text-button" onClick={() => onOpen({ type: 'criterion', id: ac.id })}>{ac.code}</button>
                    <span className={`coverage-badge coverage-${ac.outcome}`}>{ac.outcome.replace('_', ' ')}</span></div>
                  <p>{ac.statement}</p>
                  {ac.cases.length === 0 && <small>No approved linked cases</small>}
                  {ac.cases.map(c => <div className="coverage-case" key={c.id}>
                    <button className="text-button" onClick={() => onOpen({ type: 'case', id: c.id })}>{c.code}</button>
                    <span>{c.status ?? 'Not run'}</span>
                    {c.run_id && <a href={`#execution-${c.run_id}`}>View execution</a>}
                  </div>)}
                </div>)}
              </div>
            </details>)}</div>}
        </>}
      </div>
    </section>
    <section className="panel quality-analytics">
      <div className="panel-heading"><div><span className="eyebrow">FAILURE ANALYSIS</span><h2>Failure investigation</h2>
        <p>Generate suggestions from failed Robot results. Execution status stays unchanged.</p></div></div>
      <div className="analytics-body">
        {failureError && <div className="error-banner" role="alert">{failureError} <button onClick={() => void loadFailures()}>Reload</button></div>}
        {!failures && !failureError && <p className="muted">Loading failure history…</p>}
        {failures && <>
          {failures.failed_runs.length === 0 ? <div className="empty"><strong>No failed executions</strong><p>Completed runs with failed cases can be analyzed here.</p></div> :
            <div className="analysis-controls"><label>Failed execution<select value={selectedRun} disabled={analyzing}
              onChange={e => setSelectedRun(e.target.value)}>
              {failures.failed_runs.map(run => <option key={run.id} value={run.id}>{run.suite_name} · {new Date(run.created_at).toLocaleString()} · {run.failed_count} failed</option>)}
            </select></label><button className="primary" disabled={analyzing || !selectedRun || !llm?.ready} onClick={() => void analyze()}>
              {analyzing ? 'Analyzing…' : 'Analyze failures'}</button></div>}
          <p className="muted">{llm?.provider === 'mock' ? 'The free mock provider uses message patterns to suggest possible causes.' : 'OpenAI analysis may incur charges when enabled.'} Review the Robot log and screenshots before acting.</p>
          <h3>Analysis history</h3>
          {failures.analyses.length === 0 ? <p className="muted">No analyses saved yet.</p> :
            <div className="coverage-list">{failures.analyses.map(a => <article className="analysis-record" key={a.id}>
              <div className="analysis-record-heading"><div><strong>{a.suite_name}</strong>
                <small>{new Date(a.created_at).toLocaleString()} · {a.provider} v{a.version}</small></div>
                <a href={`#execution-${a.run_id}`}>View execution</a></div>
              {a.items.map(item => <div className="analysis-item" key={item.case_id}>
                <div><button className="text-button" onClick={() => onOpen({ type: 'case', id: item.case_id })}>{item.code}</button>
                  <span className="coverage-badge">{item.cause}</span></div>
                <p>{item.summary}</p><small>{item.evidence}</small>
                <ul>{item.suggested_checks.map(check => <li key={check}>{check}</li>)}</ul>
              </div>)}
            </article>)}</div>}
        </>}
      </div>
    </section>
  </>
}
