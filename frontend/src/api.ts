export type ProjectStatus = 'active' | 'archived'
export interface Project {
  id: string
  name: string
  description: string
  status: ProjectStatus
  created_at: string
  updated_at: string
}
export type ProjectInput = Pick<Project, 'name' | 'description'>
export type ProjectUpdate = ProjectInput & { status: ProjectStatus }

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...options?.headers },
  })
  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') message = body.detail
      else if (Array.isArray(body.detail)) message = body.detail.map((item: { msg: string }) => item.msg).join('; ')
    } catch { /* Preserve the HTTP error when the response is not JSON. */ }
    throw new Error(message)
  }
  return response.json() as Promise<T>
}

export const projectsApi = {
  list: () => request<Project[]>('/projects'),
  create: (data: ProjectInput) => request<Project>('/projects', { method: 'POST', body: JSON.stringify(data) }),
  update: (id: string, data: ProjectUpdate) => request<Project>(`/projects/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
}
