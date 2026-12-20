import { api } from "@/api/client"
import { loadAllPages } from "@/api/cursor"
import type { components } from "@/api/schema.gen"

export type Workspace = components["schemas"]["WorkspaceRead"]
export type WorkspaceList = components["schemas"]["WorkspaceList"]

export async function listWorkspaces(includeArchived = false): Promise<WorkspaceList> {
  const items = await loadAllPages<Workspace>((cursor) => {
    const params = new URLSearchParams({ limit: "200" })
    if (cursor) params.set("cursor", cursor)
    if (includeArchived) params.set("include_archived", "true")
    return api<WorkspaceList>(`/workspaces?${params.toString()}`)
  })
  return { items, next_cursor: null }
}
