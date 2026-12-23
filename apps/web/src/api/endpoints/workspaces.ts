import { api } from "@/api/client"
import { loadAllPages } from "@/api/cursor"
import type { components } from "@/api/schema.gen"

export type Workspace = components["schemas"]["WorkspaceRead"]
export type WorkspaceList = components["schemas"]["WorkspaceList"]
export type WorkspaceCreate = components["schemas"]["WorkspaceCreate"]
export type WorkspaceUpdate = components["schemas"]["WorkspaceUpdate"]

export async function listWorkspaces(includeArchived = false): Promise<WorkspaceList> {
  const items = await loadAllPages<Workspace>((cursor) => {
    const params = new URLSearchParams({ limit: "200" })
    if (cursor) params.set("cursor", cursor)
    if (includeArchived) params.set("include_archived", "true")
    return api<WorkspaceList>(`/workspaces?${params.toString()}`)
  })
  return { items, next_cursor: null }
}

export function createWorkspace(input: WorkspaceCreate): Promise<Workspace> {
  return api<Workspace>("/workspaces", {
    method: "POST",
    body: JSON.stringify(input),
  })
}

export function updateWorkspace(
  workspaceSlug: string,
  input: WorkspaceUpdate,
): Promise<Workspace> {
  return api<Workspace>(`/workspaces/${encodeURIComponent(workspaceSlug)}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  })
}

export function archiveWorkspace(workspaceSlug: string): Promise<Workspace> {
  return api<Workspace>(
    `/workspaces/${encodeURIComponent(workspaceSlug)}/archive`,
    { method: "POST" },
  )
}

export function unarchiveWorkspace(workspaceSlug: string): Promise<Workspace> {
  return api<Workspace>(
    `/workspaces/${encodeURIComponent(workspaceSlug)}/unarchive`,
    { method: "POST" },
  )
}
