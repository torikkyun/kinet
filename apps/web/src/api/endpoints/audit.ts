import { api } from "@/api/client"
import { loadAllPages } from "@/api/cursor"
import type { components, operations } from "@/api/schema.gen"

export type AuditActor = components["schemas"]["AuditActorRead"]
export type AuditActorType = AuditActor["actor_type"]
export type AuditLog = components["schemas"]["AuditLogRead"]
export type AuditLogList = components["schemas"]["AuditLogList"]
export type AuditResourceType = components["schemas"]["AuditResourceType"]
type InstanceAuditQuery = NonNullable<
  operations["list_instance_audit_logs_api_v1_audit_logs_get"]["parameters"]["query"]
>

export type AuditLogFilters = Omit<InstanceAuditQuery, "cursor" | "limit">

export function auditQuery(
  filters: AuditLogFilters,
  cursor: string | null,
): string {
  const params = new URLSearchParams({ limit: "50" })
  if (cursor) params.set("cursor", cursor)
  for (const [key, value] of Object.entries(filters)) {
    if (value) params.set(key, String(value))
  }
  return `?${params.toString()}`
}

function workspaceAuditPath(workspaceSlug: string, suffix: string): string {
  return `/workspaces/${encodeURIComponent(workspaceSlug)}/${suffix}`
}

export function listWorkspaceAuditLogs(
  workspaceSlug: string,
  filters: AuditLogFilters,
  cursor: string | null,
): Promise<AuditLogList> {
  return api<AuditLogList>(
    `${workspaceAuditPath(workspaceSlug, "audit-logs")}${auditQuery(filters, cursor)}`,
  )
}

export function listInstanceAuditLogs(
  filters: AuditLogFilters,
  cursor: string | null,
): Promise<AuditLogList> {
  return api<AuditLogList>(`/audit-logs${auditQuery(filters, cursor)}`)
}

export async function listWorkspaceAuditActors(
  workspaceSlug: string,
): Promise<AuditActor[]> {
  const path = workspaceAuditPath(workspaceSlug, "audit-actors")
  return loadAllPages<AuditActor>((cursor) => {
    const params = new URLSearchParams({ limit: "200" })
    if (cursor) params.set("cursor", cursor)
    return api<components["schemas"]["AuditActorList"]>(
      `${path}?${params.toString()}`,
    )
  })
}

export async function listInstanceAuditActors(
  workspace?: string,
): Promise<AuditActor[]> {
  return loadAllPages<AuditActor>((cursor) => {
    const params = new URLSearchParams({ limit: "200" })
    if (cursor) params.set("cursor", cursor)
    if (workspace) params.set("workspace", workspace)
    return api<components["schemas"]["AuditActorList"]>(
      `/audit-actors?${params.toString()}`,
    )
  })
}
