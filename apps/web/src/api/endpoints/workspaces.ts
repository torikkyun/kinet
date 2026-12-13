import { api } from "@/api/client"
import type { components } from "@/api/schema.gen"

export type Workspace = components["schemas"]["WorkspaceRead"]
export type WorkspaceList = components["schemas"]["WorkspaceList"]

// S5: gom đủ mọi trang, nếu không workspace thứ 51 sẽ báo không tìm thấy.
export async function listWorkspaces(): Promise<WorkspaceList> {
  const items: Workspace[] = []
  let cursor: string | null = null

  do {
    const params = new URLSearchParams({ limit: "200" })
    if (cursor) params.set("cursor", cursor)
    const page = await api<WorkspaceList>(`/workspaces?${params.toString()}`)
    items.push(...page.items)
    cursor = page.next_cursor ?? null
  } while (cursor)

  return { items, next_cursor: null }
}
