import { request } from './api'

export type RequirementStatus = 'draft' | 'approved' | 'excluded'
export interface SourceDocument {
  id: string
  project_id: string
  filename: string
  media_type: string
  size: number
  created_at: string
}
export interface SourceBlock { location: string, text: string }
export interface DocumentDetail extends SourceDocument { blocks: SourceBlock[] }
export interface Requirement {
  id: string
  project_id: string
  document_id: string
  code: string
  position: number
  statement: string
  source_text: string
  source_location: string
  status: RequirementStatus
  updated_at: string
}
const base = (project: string) => `/projects/${project}`
export const requirementsApi = {
  documents: (project: string) => request<SourceDocument[]>(`${base(project)}/documents`),
  upload: (project: string, file: File) => request<SourceDocument>(
    `${base(project)}/documents?filename=${encodeURIComponent(file.name)}`,
    { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file },
  ),
  document: (project: string, id: string) => request<DocumentDetail>(`${base(project)}/documents/${id}`),
  fileUrl: (project: string, id: string) => `/api${base(project)}/documents/${id}/file`,
  list: (project: string) => request<Requirement[]>(`${base(project)}/requirements`),
  update: (project: string, id: string, statement: string, status: RequirementStatus) =>
    request<Requirement>(`${base(project)}/requirements/${id}`, { method: 'PUT', body: JSON.stringify({ statement, status }) }),
}
