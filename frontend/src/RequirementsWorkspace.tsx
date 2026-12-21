import { useEffect, useMemo, useState } from 'react'
import type { ChangeEvent } from 'react'
import { Icon } from './icons'
import { requirementsApi } from './requirementsApi'
import type { DocumentDetail, Requirement, RequirementStatus, SourceDocument } from './requirementsApi'
import './requirements.css'

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : 'Something went wrong. Please try again.'
}

function RequirementEditor({ projectId, requirement, document, onClose, onSaved }: {
  projectId: string, requirement: Requirement, document?: SourceDocument,
  onClose: () => void, onSaved: (requirement: Requirement) => void,
}) {
  const [statement, setStatement] = useState(requirement.statement)
  const [source, setSource] = useState<DocumentDetail>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    let active = true
    requirementsApi.document(projectId, requirement.document_id)
      .then(data => { if (active) setSource(data) })
      .catch(err => { if (active) setError(errorMessage(err)) })
    return () => { active = false }
  }, [projectId, requirement.document_id])
  async function save(status: RequirementStatus) {
    if (!statement.trim()) { setError('Enter a requirement statement.'); return }
    setBusy(true); setError('')
    try { onSaved(await requirementsApi.update(projectId, requirement.id, statement.trim(), status)) }
    catch (err) { setError(errorMessage(err)) }
    finally { setBusy(false) }
  }
  const block = source?.blocks.find(item => item.location === requirement.source_location)
  return <div className="overlay" onMouseDown={event => { if (event.target === event.currentTarget && !busy) onClose() }}>
    <section className="dialog requirement-dialog" role="dialog" aria-modal="true" aria-labelledby="requirement-title">
      <div className="dialog-heading"><div><span className="eyebrow">REQUIREMENT REVIEW</span><h2 id="requirement-title">{requirement.code}</h2></div>
        <button className="icon-button" aria-label="Close review" onClick={onClose} disabled={busy}><Icon name="close"/></button></div>
      <label className="review-label">Requirement statement
        <textarea autoFocus rows={5} maxLength={10000} value={statement} onChange={event => setStatement(event.target.value)}/>
      </label>
      <div className="source-excerpt"><strong>Original source</strong><small>{document?.filename ?? 'Document'} · {requirement.source_location}</small>
        <blockquote>{requirement.source_text}</blockquote>
        {block && block.text !== requirement.source_text && <details><summary>View source context</summary><p>{block.text}</p></details>}
        <a href={requirementsApi.fileUrl(projectId, requirement.document_id)} download>Download original</a>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="review-actions">
        <button className="secondary" disabled={busy} onClick={() => void save('excluded')}>Exclude</button>
        <button className="secondary" disabled={busy} onClick={() => void save('draft')}>Save draft</button>
        <button className="primary" disabled={busy} onClick={() => void save('approved')}>{busy ? 'Saving…' : 'Approve'}</button>
      </div>
    </section>
  </div>
}

export default function RequirementsWorkspace({ projectId, onChange, focusId, onFocused }: {
  projectId: string, onChange: () => void, focusId?: string, onFocused: () => void,
}) {
  const [documents, setDocuments] = useState<SourceDocument[]>([])
  const [requirements, setRequirements] = useState<Requirement[]>([])
  const [documentId, setDocumentId] = useState('')
  const [status, setStatus] = useState('all')
  const [search, setSearch] = useState('')
  const [editing, setEditing] = useState<Requirement>()
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState('')

  async function load() {
    setLoading(true); setError('')
    try {
      const [docs, items] = await Promise.all([requirementsApi.documents(projectId), requirementsApi.list(projectId)])
      setDocuments(docs); setRequirements(items)
    } catch (err) { setError(errorMessage(err)) }
    finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [projectId])
  useEffect(() => {
    const item = requirements.find(r => r.id === focusId)
    if (item) { setEditing(item); onFocused() }
  }, [focusId, requirements, onFocused])
  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    if (!/\.(txt|md|pdf|docx)$/i.test(file.name) || file.size > 10 * 1024 * 1024) {
      setError('Choose a TXT, Markdown, PDF or DOCX file up to 10 MB.'); return
    }
    setUploading(true); setError('')
    try {
      const document = await requirementsApi.upload(projectId, file)
      setDocumentId(document.id); setStatus('all'); setSearch('')
      await load()
      onChange()
    } catch (err) { setError(errorMessage(err)) }
    finally { setUploading(false) }
  }
  const visible = useMemo(() => requirements.filter(item =>
    (!documentId || item.document_id === documentId) &&
    (status === 'all' || item.status === status) &&
    `${item.code} ${item.statement}`.toLowerCase().includes(search.toLowerCase())
  ), [requirements, documentId, status, search])
  function saved(item: Requirement) {
    setRequirements(current => current.map(old => old.id === item.id ? item : old))
    setEditing(undefined)
    onChange()
  }
  return <section className="requirements-workspace">
    <div className="panel requirements-panel">
      <div className="panel-heading"><div><span className="eyebrow">SOURCE DOCUMENTS</span><h2>Requirements workspace</h2>
        <p>Upload documents and review extracted statements.</p></div>
        <label className={`primary upload-button ${uploading ? 'disabled' : ''}`}>
          <Icon name="plus" size={17}/>{uploading ? 'Uploading…' : 'Upload document'}
          <input type="file" accept=".txt,.md,.pdf,.docx" disabled={uploading} onChange={event => void upload(event)} />
        </label>
      </div>
      <div className="requirements-body">
        <p className="muted">TXT, Markdown, PDF or DOCX · Up to 10 MB. Text is extracted for manual review.</p>
        {error && <div className="error-banner" role="alert">{error} <button onClick={() => void load()}>Reload</button></div>}
        {loading ? <p className="muted">Loading requirements…</p> : documents.length === 0 ?
          <div className="empty"><div className="empty-icon"><Icon name="layers"/></div><strong>No source documents yet</strong><p>Upload a requirements document to begin review.</p></div> :
          <><div className="requirements-filters">
            <label>Source document<select value={documentId} onChange={event => setDocumentId(event.target.value)}>
              <option value="">All documents</option>{documents.map(doc => <option key={doc.id} value={doc.id}>{doc.filename}</option>)}
            </select></label>
            <label>Review status<select value={status} onChange={event => setStatus(event.target.value)}>
              <option value="all">All statuses</option><option value="draft">Draft</option><option value="approved">Approved</option><option value="excluded">Excluded</option>
            </select></label>
            <label>Search<input placeholder="ID or statement" value={search} onChange={event => setSearch(event.target.value)}/></label>
          </div>
          <div className="review-summary">{visible.length} of {requirements.length} requirements</div>
          {visible.length === 0 ? <div className="empty"><strong>No matching requirements</strong><p>Change the filters to see more.</p></div> :
            <div className="table-wrap"><table className="requirements-table"><thead><tr><th>Requirement</th><th>Source</th><th>Status</th><th>Review</th></tr></thead>
              <tbody>{visible.map(item => <tr key={item.id}>
                <td><strong className="requirement-code">{item.code}</strong><div className="statement-preview">{item.statement}</div></td>
                <td>{documents.find(doc => doc.id === item.document_id)?.filename}<small>{item.source_location}</small></td>
                <td><span className={`badge review-${item.status}`}>{item.status}</span></td>
                <td><button className="secondary" onClick={() => setEditing(item)}>Review</button></td>
              </tr>)}</tbody></table></div>}
          </>}
      </div>
    </div>
    {editing && <RequirementEditor key={editing.id} projectId={projectId} requirement={editing}
      document={documents.find(doc => doc.id === editing.document_id)} onClose={() => setEditing(undefined)} onSaved={saved}/>}
  </section>
}
