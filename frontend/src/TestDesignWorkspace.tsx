import { useEffect, useState } from 'react'
import { generationApi } from './generationApi'
import type { Analysis, CaseStatus, CaseUpdate, Category, Criterion, Priority, TestCase } from './generationApi'
import { requirementsApi } from './requirementsApi'
import type { Requirement } from './requirementsApi'
import { Icon } from './icons'
import type { WorkspaceFocus } from './ProjectQualityWorkspace'
import type { LlmSettings } from './llmApi'
import './testDesign.css'

function message(error: unknown) {
  return error instanceof Error ? error.message : 'Something went wrong. Please try again.'
}

function CaseEditor({ item, analysis, onClose, onSave, onOpen }: {
  item: TestCase, analysis: Analysis, onClose: () => void, onSave: (data: CaseUpdate) => Promise<void>,
  onOpen: (focus: WorkspaceFocus) => void,
}) {
  const [title, setTitle] = useState(item.title)
  const [reason, setReason] = useState(item.reason)
  const [steps, setSteps] = useState(item.steps.join('\n'))
  const [expected, setExpected] = useState(item.expected)
  const [category, setCategory] = useState<Category>(item.category)
  const [priority, setPriority] = useState<Priority>(item.priority)
  const [selected, setSelected] = useState(item.criteria.filter(c => c.status !== 'excluded').map(c => c.id))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function save(status: CaseStatus) {
    const lines = steps.split('\n').map(s => s.trim()).filter(Boolean)
    if (!title.trim() || !reason.trim() || !expected.trim() || !lines.length || !selected.length) {
      setError('Enter a title, reason, steps, expected behavior and select at least one criterion.'); return
    }
    setBusy(true); setError('')
    try { await onSave({ title: title.trim(), reason: reason.trim(), steps: lines, expected: expected.trim(), category, priority, status, criterion_ids: selected }) }
    catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }
  useEffect(() => {
    function keydown(event: KeyboardEvent) { if (event.key === 'Escape' && !busy) onClose() }
    window.addEventListener('keydown', keydown)
    return () => window.removeEventListener('keydown', keydown)
  }, [busy, onClose])
  return <div className="overlay" onMouseDown={event => { if (event.target === event.currentTarget && !busy) onClose() }}>
    <section className="dialog design-dialog" role="dialog" aria-modal="true" aria-labelledby="case-title">
      <div className="dialog-heading"><div><span className="eyebrow">TEST CASE REVIEW</span><h2 id="case-title">{item.code}</h2></div>
        <button className="icon-button" disabled={busy} onClick={onClose} aria-label="Close test case"><Icon name="close"/></button></div>
      <div className="design-form">
        <p className="muted">Parent requirement · <button className="text-button" onClick={() => {
          onClose(); onOpen({ type: 'requirement', id: analysis.requirement_id })
        }}>{analysis.requirement_code}</button></p>
        <p className="muted">Scenario · {analysis.scenarios.find(s => s.id === item.scenario_id)?.code ?? '—'}</p>
        <label>Title<input autoFocus value={title} maxLength={500} onChange={e => setTitle(e.target.value)}/></label>
        <label>Reason<textarea value={reason} maxLength={4000} onChange={e => setReason(e.target.value)} rows={2}/></label>
        <label>Steps, one per line<textarea value={steps} onChange={e => setSteps(e.target.value)} rows={4}/></label>
        <label>Expected behavior<textarea value={expected} maxLength={10000} onChange={e => setExpected(e.target.value)} rows={3}/></label>
        <div className="design-form-row">
          <label>Category<select value={category} onChange={e => setCategory(e.target.value as Category)}>
            {(['positive','negative','boundary','other'] as const).map(v => <option key={v} value={v}>{v}</option>)}</select></label>
          <label>Priority<select value={priority} onChange={e => setPriority(e.target.value as Priority)}>
            {(['low','medium','high'] as const).map(v => <option key={v} value={v}>{v}</option>)}</select></label>
        </div>
        <fieldset className="criterion-options"><legend>Acceptance criteria validated</legend>
          {analysis.criteria.filter(c => c.status !== 'excluded').map(c => <label key={c.id}>
            <input type="checkbox" checked={selected.includes(c.id)} onChange={e => setSelected(old =>
              e.target.checked ? [...old, c.id] : old.filter(id => id !== c.id))}/>
            <span>{c.code} · {c.statement}</span></label>)}
        </fieldset>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="review-actions">
          <button className="secondary" disabled={busy} onClick={() => void save('excluded')}>Exclude</button>
          <button className="secondary" disabled={busy} onClick={() => void save('draft')}>Save draft</button>
          <button className="primary" disabled={busy} onClick={() => void save('approved')}>{busy ? 'Saving…' : 'Approve'}</button>
        </div>
      </div>
    </section>
  </div>
}

function CriterionEditor({ projectId, analysisId, item, onClose, onSaved }: {
  projectId: string, analysisId: string, item?: Criterion, onClose: () => void, onSaved: () => void,
}) {
  const [statement, setStatement] = useState(item?.statement ?? '')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function save(status: CaseStatus) {
    if (!statement.trim()) { setError('Enter an acceptance criterion.'); return }
    setBusy(true); setError('')
    try { await generationApi.saveCriterion(projectId, analysisId, item?.id, statement.trim(), status); onSaved() }
    catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }
  return <div className="overlay"><section className="dialog design-dialog" role="dialog" aria-modal="true" aria-labelledby="criterion-title">
    <div className="dialog-heading"><div><span className="eyebrow">ACCEPTANCE CRITERION</span><h2 id="criterion-title">{item?.code ?? 'Add criterion'}</h2></div>
      <button className="icon-button" disabled={busy} onClick={onClose} aria-label="Close criterion"><Icon name="close"/></button></div>
    <div className="design-form"><label>Criterion statement<textarea autoFocus rows={5} maxLength={10000} value={statement} onChange={e => setStatement(e.target.value)}/></label>
      <p className="muted">Changing a criterion returns linked approved cases to draft for review.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="review-actions">
        {item && <button className="secondary" disabled={busy} onClick={() => void save('excluded')}>Exclude</button>}
        <button className="secondary" disabled={busy} onClick={() => void save('draft')}>Save draft</button>
        <button className="primary" disabled={busy} onClick={() => void save('approved')}>Approve</button>
      </div></div>
  </section></div>
}

export default function TestDesignWorkspace({ projectId, refreshKey, onChange, focus, onFocused, onOpen, llm, onLlmActivity }: {
  projectId: string, refreshKey: number, onChange: () => void, focus?: WorkspaceFocus, onFocused: () => void,
  onOpen: (focus: WorkspaceFocus) => void,
  llm?: LlmSettings, onLlmActivity: () => void,
}) {
  const [analyses, setAnalyses] = useState<Analysis[]>([])
  const [requirements, setRequirements] = useState<Requirement[]>([])
  const [loading, setLoading] = useState(true)
  const [generating, setGenerating] = useState(false)
  const [confirmRegeneration, setConfirmRegeneration] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [editing, setEditing] = useState<TestCase>()
  const [criterionEditor, setCriterionEditor] = useState<{ analysisId: string, item?: Criterion }>()
  const [history, setHistory] = useState(false)
  async function load() {
    setLoading(true); setError('')
    try {
      const [design, reqs] = await Promise.all([generationApi.list(projectId), requirementsApi.list(projectId)])
      setAnalyses(design); setRequirements(reqs)
    } catch (err) { setError(message(err)) }
    finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [projectId, refreshKey])
  useEffect(() => {
    if (!focus) return
    for (const analysis of analyses.filter(a => a.current)) {
      if (focus.type === 'case') {
        const item = analysis.cases.find(c => c.id === focus.id)
        if (item) { setEditing(item); onFocused(); return }
      }
      if (focus.type === 'criterion') {
        const item = analysis.criteria.find(c => c.id === focus.id)
        if (item) { setCriterionEditor({ analysisId: analysis.id, item }); onFocused(); return }
      }
    }
  }, [focus, analyses, onFocused])
  const approved = requirements.filter(r => r.status === 'approved')
  const pending = approved.filter(r => !analyses.some(a => a.requirement_id === r.id && a.current)).length
  const visible = analyses.filter(a => history || a.current)
  const editingAnalysis = editing && analyses.find(a => a.cases.some(c => c.id === editing.id))
  async function generate(regenerate = false) {
    setConfirmRegeneration(false)
    setGenerating(true); setError(''); setNotice('')
    try {
      const result = await generationApi.generate(projectId, regenerate)
      setNotice(`Generated design for ${result.generated} requirement(s). ${result.unchanged} unchanged.`)
      onChange()
    } catch (err) { setError(message(err)) }
    finally { setGenerating(false); onLlmActivity() }
  }
  async function saveCase(data: CaseUpdate) {
    if (!editing) return
    const updated = await generationApi.update(projectId, editing.id, data)
    setAnalyses(current => current.map(a => ({ ...a, cases: a.cases.map(c => c.id === updated.id ? updated : c) })))
    setEditing(undefined)
    setNotice(`${updated.code} saved.`)
    onChange()
  }
  return <section className="panel test-design">
    <div className="panel-heading"><div><span className="eyebrow">TEST DESIGN</span><h2>Generated test design</h2>
      <p>Generate and review criteria, scenarios and test cases.</p></div>
      <div className="review-actions">
        {approved.length > pending && <button className="secondary" disabled={loading || generating || !llm?.ready}
          onClick={() => setConfirmRegeneration(true)}>Regenerate all</button>}
        <button className="primary" disabled={loading || generating || pending === 0 || !llm?.ready} onClick={() => void generate()}>
          <Icon name="plus" size={17}/>{generating ? 'Generating…' : llm?.provider === 'openai' ? 'Generate with OpenAI' : 'Generate with mock'}</button>
      </div>
    </div>
    <div className="design-body">
      <div className="design-info"><span className="mock-badge">{llm?.provider === 'mock' ? 'Mock provider' : llm?.provider === 'openai' ? 'OpenAI provider' : 'Provider unavailable'}</span>
        <span>{approved.length} approved requirements · {pending} ready to generate</span></div>
      <p className="muted">{llm?.provider === 'mock' ? 'Local, deterministic templates. No API key or paid service is used.' : 'Review provider settings before generating. OpenAI requests may incur charges.'} Review the generated content before approving it.</p>
      {confirmRegeneration && <div className="design-questions" role="alert">
        <strong>Generate a new revision for every approved requirement?</strong>
        <p>Current designs remain in history. New cases need approval and new automation suites. {llm?.provider === 'openai' ? 'This sends requests to OpenAI and may incur charges.' : ''}</p>
        <div className="review-actions">
          <button className="secondary" onClick={() => setConfirmRegeneration(false)}>Cancel</button>
          <button className="primary" disabled={generating || !llm?.ready} onClick={() => void generate(true)}>Confirm regeneration</button>
        </div>
      </div>}
      {error && <div className="error-banner" role="alert">{error} <button onClick={() => void load()}>Reload</button></div>}
      {notice && <p className="design-notice" role="status">{notice}</p>}
      {loading ? <p className="muted">Loading test design…</p> : <>
        {analyses.length > 0 && <label className="history-toggle"><input type="checkbox" checked={history} onChange={e => setHistory(e.target.checked)}/> Show previous revisions</label>}
        {visible.length === 0 && <div className="empty"><div className="empty-icon"><Icon name="layers"/></div>
          <strong>No current generated design</strong><p>Approve requirements above, then generate their test design.</p></div>}
        <div className="design-list">{visible.map(a => {
          const req = requirements.find(r => r.id === a.requirement_id)
          return <article className="design-card" key={a.id}>
            <div className="design-card-heading"><div><strong>{a.requirement_code}</strong>
              <span className="revision-label">Revision {a.revision} · {a.run.provider} v{a.run.version}</span></div>
              {!a.current && <span className="badge review-excluded">Previous / outdated</span>}</div>
            <p className="snapshot">{a.statement_snapshot}</p>
            {req && <p className="muted">Source · {req.source_location} · <a href={requirementsApi.fileUrl(projectId, req.document_id)} download>Original document</a></p>}
            {a.questions.length > 0 && <div className="design-questions"><strong>Review questions</strong><ul>{a.questions.map(q => <li key={q}>{q}</li>)}</ul></div>}
            <div className="design-section"><div className="design-section-heading"><h3>Acceptance criteria</h3>
              {a.current && <button className="text-button" onClick={() => setCriterionEditor({ analysisId: a.id })}>Add criterion</button>}</div>
              {a.criteria.map(c => <p key={c.id}><strong>{c.code}</strong> · {c.statement} <span className={`badge review-${c.status}`}>{c.status}</span>
                {a.current && <button className="text-button" onClick={() => setCriterionEditor({ analysisId: a.id, item: c })}>Review</button>}</p>)}</div>
            <div className="design-section"><h3>Scenarios</h3>{a.scenarios.map(s =>
              <p key={s.id}><strong>{s.code}</strong> · {s.title} <span className="revision-label">({s.criteria.map(c => c.code).join(', ')})</span></p>)}</div>
            <div className="design-section"><h3>Test cases</h3>{a.cases.map(c =>
              <div className="case-row" key={c.id}><div><strong>{c.code}</strong> · {c.title}
                <small>{c.category} · {c.priority} · {c.criteria.map(x => x.code).join(', ')}</small></div>
                <span className={`badge review-${c.status}`}>{c.status}</span>
                <button className="secondary" disabled={!a.current} onClick={() => setEditing(c)}>Review</button>
              </div>)}</div>
          </article>
        })}</div>
      </>}
    </div>
    {editing && editingAnalysis && <CaseEditor key={editing.id} item={editing} analysis={editingAnalysis}
      onClose={() => setEditing(undefined)} onSave={saveCase} onOpen={onOpen}/>}
    {criterionEditor && <CriterionEditor projectId={projectId} {...criterionEditor} onClose={() => setCriterionEditor(undefined)}
      onSaved={() => { setCriterionEditor(undefined); setNotice('Acceptance criterion saved.'); onChange() }}/>}
  </section>
}
