import { api } from "@/api/client"
import type { components } from "@/api/schema.gen"

export type Workspace = components["schemas"]["WorkspaceRead"]
export type WorkspaceList = components["schemas"]["WorkspaceList"]

export function listWorkspaces() {
  return api<WorkspaceList>("/workspaces")
}
