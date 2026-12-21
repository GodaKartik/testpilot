import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { projectsApi } from './api'
import type { Project, ProjectStatus } from './api'
import { BrandMark, Icon } from './icons'
import ProjectQualityWorkspace from './ProjectQualityWorkspace'

type View = 'overview' | 'projects' | 'archived' | 'detail'
type Editor = { project?: Project } | null

function formatDate(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
}

function HeroArt() {
  return <svg className="hero-art" viewBox="0 0 320 160" fill="none" aria-hidden="true">
    <defs><linearGradient id="card" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#fff" stopOpacity=".95"/><stop offset="1" stopColor="#dcd6ff" stopOpacity=".8"/></linearGradient></defs>
    <g stroke="#c8bcff" strokeOpacity=".35"><path d="M0 130 320 42M0 148 320 60M0 112 320 24M0 94 320 6M40 160 320 83M110 160 320 103M180 160 320 123"/><path d="m50 0 90 160M90 0l90 160M130 0l90 160M170 0l90 160M210 0l90 160"/></g>
    <g transform="translate(95 20) rotate(-8 78 57)"><rect x="7" y="9" width="157" height="112" rx="12" fill="#322685" fillOpacity=".25"/><rect width="157" height="112" rx="12" fill="url(#card)"/><rect x="13" y="15" width="22" height="22" rx="6" fill="#7665e8"/><path d="m19 26 4 4 7-9" stroke="white" strokeWidth="2.5" strokeLinecap="round"/><path d="M44 22h86M44 30h60" stroke="#a89be9" strokeWidth="5" strokeLinecap="round"/><rect x="13" y="48" width="130" height="8" rx="4" fill="#b3a8f0"/><rect x="13" y="65" width="95" height="7" rx="3.5" fill="#c3baf5"/><rect x="13" y="81" width="114" height="7" rx="3.5" fill="#c3baf5"/></g>
    <g transform="translate(236 86) rotate(10)"><rect width="42" height="42" rx="13" fill="#9e8cfa"/><path d="m11 22 7 7 14-16" stroke="white" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round"/></g>
  </svg>
}

function ProjectEditor({ editor, onClose, onSave }: { editor: Exclude<Editor, null>, onClose: () => void, onSave: (name: string, description: string, status: ProjectStatus) => Promise<void> }) {
  const [name, setName] = useState(editor.project?.name ?? '')
  const [description, setDescription] = useState(editor.project?.description ?? '')
  const [status, setStatus] = useState<ProjectStatus>(editor.project?.status ?? 'active')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!name.trim()) { setError('Enter a project name.'); return }
    setBusy(true); setError('')
    try { await onSave(name.trim(), description.trim(), status) }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not save project.') }
    finally { setBusy(false) }
  }
  useEffect(() => {
    function keydown(event: KeyboardEvent) { if (event.key === 'Escape' && !busy) onClose() }
    window.addEventListener('keydown', keydown)
    return () => window.removeEventListener('keydown', keydown)
  }, [onClose, busy])
  return <div className="overlay" onMouseDown={event => { if (event.target === event.currentTarget && !busy) onClose() }}>
    <section className="dialog" role="dialog" aria-modal="true" aria-labelledby="dialog-title">
      <div className="dialog-heading"><div><span className="eyebrow">PROJECT WORKSPACE</span><h2 id="dialog-title">{editor.project ? 'Edit project' : 'Create a project'}</h2></div><button className="icon-button" onClick={onClose} disabled={busy} aria-label="Close"><Icon name="close"/></button></div>
      <form onSubmit={submit}>
        <label>Project name<input autoFocus required maxLength={120} value={name} onChange={e => setName(e.target.value)} placeholder="e.g. Customer portal" /></label>
        <label>Description<textarea maxLength={4000} value={description} onChange={e => setDescription(e.target.value)} placeholder="What is this project testing?" rows={4}/></label>
        {editor.project && <label>Status<select value={status} onChange={e => setStatus(e.target.value as ProjectStatus)}><option value="active">Active</option><option value="archived">Archived</option></select></label>}
        {error && <p className="error" role="alert">{error}</p>}
        <div className="dialog-actions"><button type="button" className="secondary" onClick={onClose} disabled={busy}>Cancel</button><button className="primary" disabled={busy}>{busy ? 'Saving…' : editor.project ? 'Save changes' : 'Create project'}</button></div>
      </form>
    </section>
  </div>
}

export default function App() {
  const [projects, setProjects] = useState<Project[]>([])
  const [view, setView] = useState<View>('overview')
  const [selectedId, setSelectedId] = useState('')
  const [editor, setEditor] = useState<Editor>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')

  async function load() {
    setLoading(true); setError('')
    try { setProjects(await projectsApi.list()) }
    catch { setError('Could not load projects. Check that the API is running and try again.') }
    finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [])
  const active = projects.filter(p => p.status === 'active')
  const archived = projects.filter(p => p.status === 'archived')
  const selected = projects.find(p => p.id === selectedId)
  const visible = useMemo(() => {
    const base = view === 'archived' ? projects.filter(p => p.status === 'archived') : projects.filter(p => p.status === 'active')
    return base.filter(p => `${p.name} ${p.description}`.toLowerCase().includes(search.toLowerCase()))
  }, [projects, view, search])
  function navigate(next: View) { setView(next); setSearch('') }
  function openProject(project: Project) { setSelectedId(project.id); navigate('detail') }
  async function save(name: string, description: string, status: ProjectStatus) {
    const result = editor?.project ? await projectsApi.update(editor.project.id, { name, description, status }) : await projectsApi.create({ name, description })
    setProjects(current => [result, ...current.filter(p => p.id !== result.id)])
    setEditor(null)
    if (!editor?.project) openProject(result)
  }
  const nav = view === 'detail' ? 'projects' : view
  const title = view === 'overview' ? 'Workspace overview' : view === 'projects' ? 'Projects' : view === 'archived' ? 'Archived projects' : 'Project details'
  return <div className="shell">
    <aside className="sidebar">
      <div className="brand"><BrandMark/><span>TestPilot</span></div>
      <div className="workspace-label">QUALITY WORKSPACE</div>
      <nav aria-label="Workspace navigation">
        {([['overview','grid','Overview'], ['projects','folder','Projects'], ['archived','archive','Archived']] as const).map(([id, icon, label]) =>
          <button key={id} className={`nav-item ${nav === id ? 'selected' : ''}`} onClick={() => navigate(id)}><Icon name={icon}/><span>{label}</span>{id === 'projects' && <span className="nav-count">{active.length}</span>}</button>)}
      </nav>
      <div className="sidebar-footer"><div className="workspace-avatar">TP</div><div><strong>Local workspace</strong><small>TestPilot · v0.1</small></div></div>
    </aside>
    <main className="main">
      <header className="topbar"><div className="breadcrumb"><Icon name="layers" size={17}/><span>Workspace</span><span className="slash">/</span><strong>{title}</strong></div><span className="environment"><i/> Local environment</span></header>
      <div className="content">
        <div className="page-heading"><div><span className="eyebrow">QUALITY ENGINEERING</span><h1>{title}</h1><p>{view === 'overview' ? 'Your quality engineering workspace at a glance.' : view === 'detail' ? 'Manage the details of your quality project.' : 'Organize and manage your quality engineering projects.'}</p></div>
          {view !== 'detail' && <button className="primary" onClick={() => setEditor({})}><Icon name="plus" size={18}/> New project</button>}
        </div>
        {error && <div className="error-banner" role="alert">{error} <button onClick={() => void load()}>Retry</button></div>}
        {view === 'overview' && <>
          <section className="hero"><div className="hero-copy"><span className="hero-label">TESTPILOT WORKSPACE</span><h2>Build quality into every release.</h2><p>Manage your projects and prepare a traceable foundation for test design.</p></div><HeroArt/></section>
          <div className="metrics">
            <Metric icon="folder" label="Active projects" value={loading ? '—' : active.length} tone="purple"/>
            <Metric icon="archive" label="Archived projects" value={loading ? '—' : archived.length} tone="blue"/>
            <Metric icon="layers" label="Total projects" value={loading ? '—' : projects.length} tone="orange"/>
          </div>
        </>}
        {view === 'detail' && selected ? <section className="panel detail-panel"><button className="text-button" onClick={() => navigate(selected.status === 'archived' ? 'archived' : 'projects')}>← Back to projects</button><div className="detail-heading"><div><span className={`badge ${selected.status}`}>{selected.status}</span><h2>{selected.name}</h2></div><button className="secondary" onClick={() => setEditor({ project: selected })}><Icon name="edit" size={17}/> Edit project</button></div><p>{selected.description || 'No description provided.'}</p><div className="detail-meta"><span>Created {formatDate(selected.created_at)}</span><span>Updated {formatDate(selected.updated_at)}</span></div></section> : view !== 'detail' && <section className="panel">
          <div className="panel-heading"><div><h2>{view === 'overview' ? 'Recent projects' : view === 'archived' ? 'Archived projects' : 'Project directory'}</h2><p>{view === 'overview' ? 'Your most recently updated active projects.' : 'Browse projects in this workspace.'}</p></div>
            {view === 'overview' ? <button className="text-button" onClick={() => navigate('projects')}>View all <Icon name="arrow" size={16}/></button> : <div className="search"><Icon name="search" size={17}/><input aria-label="Search projects" placeholder="Search projects" value={search} onChange={e => setSearch(e.target.value)}/></div>}
          </div>
          {loading ? <div className="empty">Loading projects…</div> : error ? <div className="empty">Projects are unavailable.</div> : (view === 'overview' ? active : visible).length === 0 ? <div className="empty"><div className="empty-icon"><Icon name="folder" size={25}/></div><strong>{search ? 'No matching projects' : view === 'archived' ? 'No archived projects' : 'No projects yet'}</strong><p>{search ? 'Try a different search.' : view === 'archived' ? 'Archived projects will appear here.' : 'Create your first project to get started.'}</p>{!search && view !== 'archived' && <button className="secondary" onClick={() => setEditor({})}><Icon name="plus" size={16}/> Create project</button>}</div> : <div className="table-wrap"><table><thead><tr><th>Project</th><th>Status</th><th>Last updated</th><th><span className="sr-only">Open</span></th></tr></thead><tbody>{(view === 'overview' ? active.slice(0, 5) : visible).map(project => <tr key={project.id}><td><button className="project-link" onClick={() => openProject(project)}><span className="project-icon"><Icon name="folder" size={18}/></span><span><strong>{project.name}</strong><small>{project.description || 'No description'}</small></span></button></td><td><span className={`badge ${project.status}`}>{project.status}</span></td><td>{formatDate(project.updated_at)}</td><td><button className="icon-button" aria-label={`Open ${project.name}`} onClick={() => openProject(project)}><Icon name="arrow" size={17}/></button></td></tr>)}</tbody></table></div>}
        </section>}
        {view === 'detail' && selected && <ProjectQualityWorkspace key={selected.id} projectId={selected.id}/>}
      </div>
    </main>
    {editor && <ProjectEditor editor={editor} onClose={() => setEditor(null)} onSave={save}/>}
  </div>
}

function Metric({ icon, label, value, tone }: { icon: string, label: string, value: number | string, tone: string }) {
  return <div className="metric"><span className={`metric-icon ${tone}`}><Icon name={icon} size={21}/></span><div><span>{label}</span><strong>{value}</strong></div></div>
}
