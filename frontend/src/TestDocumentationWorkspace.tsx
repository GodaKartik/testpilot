import { useEffect, useState } from 'react'
import { documentationApi } from './documentationApi'
import type { DocumentFormat, DocumentSummary, TestDocument } from './documentationApi'
import './testDocumentation.css'

const formats: { key: DocumentFormat, label: string }[] = [
  { key: 'pdf', label: 'PDF' }, { key: 'xlsx', label: 'Excel' }, { key: 'csv', label: 'CSV' }, { key: 'md', label: 'Markdown' },
]
const message = (error: unknown) => error instanceof Error ? error.message : 'Documentation could not be loaded.'

function DocumentPreview({ projectId, document }: { projectId: string, document: TestDocument }) {
  const snap = document.snapshot
  const [exportError, setExportError] = useState('')
  const [exporting, setExporting] = useState<DocumentFormat>()
  async function download(format: DocumentFormat) {
    setExportError(''); setExporting(format)
    try {
      const response = await fetch(documentationApi.download(projectId, document.id, format))
      if (!response.ok) {
        let detail = 'Export failed. Please try again.'
        try { const body = await response.json(); if (typeof body.detail === 'string') detail = body.detail } catch { /* Keep the fallback. */ }
        throw new Error(detail)
      }
      const url = URL.createObjectURL(await response.blob())
      const link = window.document.createElement('a')
      link.href = url; link.download = `testpilot-${document.id}.${format}`; link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (err) { setExportError(message(err)) }
    finally { setExporting(undefined) }
  }
  return <div className="document-preview">
    <div className="document-preview-heading"><div><span className="eyebrow">SAVED SNAPSHOT</span><h3>{document.title}</h3>
      <p className="muted">{snap.project_name} · {new Date(document.created_at).toLocaleString()}</p></div>
      <div className="document-downloads">{formats.map(format =>
        <a key={format.key} className="secondary csv-link" href={documentationApi.download(projectId, document.id, format.key)} download
          onClick={event => { event.preventDefault(); if (!exporting) void download(format.key) }}>
          {exporting === format.key ? 'Exporting…' : format.label}</a>)}</div>
    </div>
    {exportError && <div className="error-banner" role="alert">{exportError}</div>}
    <div className="document-totals">
      {([['Requirements', snap.requirement_counts], ['Criteria', snap.criterion_counts], ['Cases', snap.case_counts]] as const).map(([label, counts]) =>
        <div key={label}><small>{label}</small><strong>{counts.total}</strong><span>{counts.executed} exercised</span></div>)}
    </div>
    <p className="muted">This snapshot includes approved requirements and cases, non-excluded criteria, and recorded execution history.</p>
    <div className="document-requirements">{snap.requirements.map(req => <details key={req.code} className="document-requirement">
      <summary><strong>{req.code}</strong> · {req.statement}</summary>
      <div className="document-detail">
        <small>Source · {req.filename} · {req.source_location} · {req.document_id}</small>
        <p><strong>Original source</strong> · {req.source_text}</p>
        <h4>Acceptance criteria</h4>
        {req.criteria.length ? req.criteria.map(c => <p key={c.code}><strong>{c.code}</strong> · {c.statement} <small>({c.status})</small></p>) : <p>No active criteria.</p>}
        <h4>Scenarios</h4>
        {req.scenarios.length ? req.scenarios.map(s => <p key={s.code}><strong>{s.code}</strong> · {s.title} <small>({s.criterion_codes.join(', ')})</small></p>) : <p>No scenarios.</p>}
        <h4>Approved test cases</h4>
        {req.cases.length === 0 && <p>No approved test cases.</p>}
        {req.cases.map(c => <article className="document-case" key={c.code}>
          <strong>{c.code} · {c.title}</strong>
          <small>{c.scenario_code} · {c.criterion_codes.join(', ')} · {c.category} · {c.priority}</small>
          <p><strong>Reason</strong> · {c.reason}</p>
          <ol>{c.steps.map((step, index) => <li key={index}>{step}</li>)}</ol>
          <p><strong>Expected</strong> · {c.expected}</p>
          {c.executions.length === 0 && <small>No recorded executions.</small>}
          {c.executions.map(run => <div key={run.run_id} className="document-execution">
            <strong>{run.status}</strong> · {run.suite_name} · {new Date(run.created_at).toLocaleString()}
            <small>{run.run_id} · {run.matches_current ? 'Matches current case' : 'Historical case version'}</small>
            {run.analysis && <p>Suggestion ({run.analysis.provider} v{run.analysis.version}) · {run.analysis.summary}</p>}
          </div>)}
        </article>)}
      </div>
    </details>)}</div>
  </div>
}

export default function TestDocumentationWorkspace({ projectId }: { projectId: string }) {
  const [documents, setDocuments] = useState<DocumentSummary[]>([])
  const [selected, setSelected] = useState<TestDocument>()
  const [title, setTitle] = useState('Test documentation')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    setLoading(true); setDocuments([]); setSelected(undefined); setError('')
    async function load() {
      try {
        const list = await documentationApi.list(projectId)
        if (!active) return
        setDocuments(list)
        if (list[0]) {
          const doc = await documentationApi.get(projectId, list[0].id)
          if (active) setSelected(doc)
        }
      } catch (err) { if (active) setError(message(err)) }
      finally { if (active) setLoading(false) }
    }
    void load()
    return () => { active = false }
  }, [projectId])
  async function generate() {
    setBusy(true); setError('')
    try {
      const doc = await documentationApi.generate(projectId, title.trim())
      setDocuments(current => [doc, ...current]); setSelected(doc)
    } catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }
  async function preview(id: string) {
    setBusy(true); setError('')
    try { setSelected(await documentationApi.get(projectId, id)) }
    catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }
  return <section className="panel documentation-workspace">
    <div className="panel-heading"><div><span className="eyebrow">DOCUMENTATION</span><h2>Test documentation</h2>
      <p>Generate a saved test document and export it in four formats.</p></div></div>
    <div className="documentation-body">
      {error && <div className="error-banner" role="alert">{error}</div>}
      <div className="document-controls"><label>Document title<input value={title} maxLength={160}
        onChange={e => setTitle(e.target.value)}/></label>
        <button className="primary" disabled={busy || loading || !title.trim()} onClick={() => void generate()}>
          {busy ? 'Working…' : 'Generate document'}</button></div>
      <h3>Document history</h3>
      {loading ? <p className="muted">Loading documents…</p> : documents.length === 0 ?
        <p className="muted">No saved documents yet. Approve a requirement to generate one.</p> :
        <div className="document-history">{documents.map(doc => <button key={doc.id} disabled={busy}
          className={selected?.id === doc.id ? 'document-selected' : ''} onClick={() => void preview(doc.id)}>
          <strong>{doc.title}</strong><small>{new Date(doc.created_at).toLocaleString()} · {doc.requirement_count} requirements · {doc.case_count} cases</small>
        </button>)}</div>}
      {selected && <DocumentPreview projectId={projectId} document={selected}/>}
    </div>
  </section>
}
