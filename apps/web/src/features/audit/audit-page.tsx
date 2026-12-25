import { useMemo } from "react"
import { useNavigate, useSearch } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
import {
  listWorkspaceAuditActors,
  exportWorkspaceAuditLogs,
  listWorkspaceAuditLogs,
  type AuditLogFilters,
} from "@/api/endpoints/audit"
import { ErrorRetry } from "@/components/error-alert"
import { NotFound } from "@/components/not-found"
import { useCurrentWorkspace } from "@/hooks/use-current-workspace"
import { useProjects } from "@/hooks/use-projects"

import { AuditLogView } from "./components/audit-log-view"
import type { AuditDataSource } from "./hooks/use-audit"
import type { AuditSearch } from "./audit-utils"
import { PageLoading } from "@/components/page-loading"

export function AuditPage() {
  const { t } = useTranslation()
  const { workspace } = useCurrentWorkspace()
  const search = useSearch({ from: "/_app/w/$workspaceSlug/audit" })
  const navigate = useNavigate({ from: "/w/$workspaceSlug/audit" })
  const projectsQuery = useProjects(
    workspace?.slug ?? "",
    Boolean(workspace?.can.read_audit),
    true,
  )
  const source = useMemo<AuditDataSource>(() => ({
    listLogs: (filters: AuditLogFilters, cursor: string | null) =>
      listWorkspaceAuditLogs(workspace?.slug ?? "", filters, cursor),
    listActors: () => listWorkspaceAuditActors(workspace?.slug ?? ""),
    exportLogs: (filters: AuditLogFilters, signal: AbortSignal) =>
      exportWorkspaceAuditLogs(workspace?.slug ?? "", filters, signal),
  }), [workspace?.slug])
  const updateSearch = (patch: Partial<AuditSearch>) => {
    void navigate({
      search: (previous) => ({ ...previous, ...patch }),
    })
  }
  const clearFilters = () => {
    void navigate({ search: {} })
  }

  if (!workspace || !workspace.can.read_audit) return <NotFound />
  if (projectsQuery.isError && projectsQuery.error instanceof ApiError && projectsQuery.error.status === 404) {
    return <NotFound />
  }
  if (projectsQuery.isLoading) return <PageLoading title={t("workspaceNav.audit")} description={t("audit.workspaceDescription")} />
  if (projectsQuery.isError) {
    return (
      <ErrorRetry error={projectsQuery.error} onRetry={() => void projectsQuery.refetch()} />
    )
  }
  if (!projectsQuery.data) return <PageLoading title={t("workspaceNav.audit")} description={t("audit.workspaceDescription")} />
  const projects = projectsQuery.data.items
    .filter(({ can }) => can.read_audit)
    .map(({ id, key, name, archived_at }) => ({
      id,
      key,
      name,
      archived: Boolean(archived_at),
    }))
  return (
    <AuditLogView
      key={workspace.slug}
      scopeKey={`workspace:${workspace.slug}`}
      description={t("audit.workspaceDescription")}
      projects={projects}
      source={source}
      search={search}
      updateSearch={updateSearch}
      clearFilters={clearFilters}
      exportScope={workspace.slug}
    />
  )
}
