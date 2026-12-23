import { useMemo } from "react"
import { useQueries, useQuery } from "@tanstack/react-query"
import { useNavigate, useSearch } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
import {
  listInstanceAuditActors,
  exportInstanceAuditLogs,
  listInstanceAuditLogs,
  type AuditLogFilters,
} from "@/api/endpoints/audit"
import { listProjects } from "@/api/endpoints/projects"
import { listWorkspaces } from "@/api/endpoints/workspaces"
import { ErrorAlert } from "@/components/error-alert"
import { NotFound } from "@/components/not-found"
import { Button } from "@/components/ui/button"
import { Field, FieldLabel } from "@/components/ui/field"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"

import { AuditLogView } from "./audit-page"
import type { AuditDataSource } from "./hooks/use-audit"
import {
  auditScopeChange,
  auditWorkspaceFromScope,
  type AuditSearch,
} from "./audit-utils"

export function GodAuditPage() {
  const { t } = useTranslation()
  const search = useSearch({ from: "/_app/god/audit" })
  const navigate = useNavigate({ from: "/god/audit" })
  const workspacesQuery = useQuery({
    queryKey: ["audit", "godmode", "workspaces"],
    queryFn: () => listWorkspaces(true),
  })
  const allProjectQueries = useQueries({
    queries: !search.scope
      ? (workspacesQuery.data?.items ?? []).map(({ slug }) => ({
          queryKey: ["audit", "godmode", "project-keys", slug],
          queryFn: () => listProjects(slug, true),
        }))
      : [],
  })
  const workspaceSlug = auditWorkspaceFromScope(search.scope)
  const projectsQuery = useQuery({
    queryKey: ["audit", "godmode", "project-keys", workspaceSlug],
    queryFn: () => listProjects(workspaceSlug ?? "", true),
    enabled: Boolean(workspaceSlug),
  })
  const source = useMemo<AuditDataSource>(() => ({
    listLogs: (filters: AuditLogFilters, cursor: string | null) =>
      listInstanceAuditLogs(filters, cursor),
    listActors: () => listInstanceAuditActors(workspaceSlug),
    exportLogs: (filters: AuditLogFilters, signal: AbortSignal) =>
      exportInstanceAuditLogs(filters, signal),
  }), [workspaceSlug])
  const updateSearch = (patch: Partial<AuditSearch>) => {
    void navigate({
      search: (previous) => ({ ...previous, ...patch }),
    })
  }
  const clearFilters = () => {
    void navigate({ search: {} })
  }

  if (workspacesQuery.isLoading) return <Skeleton className="h-72 w-full" />
  if (workspacesQuery.isError) {
    if (workspacesQuery.error instanceof ApiError && workspacesQuery.error.status === 404) {
      return <NotFound />
    }
    return (
      <div className="flex flex-col items-start gap-3">
        <ErrorAlert error={workspacesQuery.error} />
        <Button variant="outline" onClick={() => void workspacesQuery.refetch()}>
          {t("common.retry")}
        </Button>
      </div>
    )
  }
  if (!workspacesQuery.data) return <Skeleton className="h-72 w-full" />
  if (
    workspaceSlug &&
    projectsQuery.isError &&
    projectsQuery.error instanceof ApiError &&
    projectsQuery.error.status === 404
  ) {
    return <NotFound />
  }
  if (workspaceSlug && projectsQuery.isError) {
    return (
      <div className="flex flex-col items-start gap-3">
        <ErrorAlert error={projectsQuery.error} />
        <Button variant="outline" onClick={() => void projectsQuery.refetch()}>
          {t("common.retry")}
        </Button>
      </div>
    )
  }

  const workspaces = workspacesQuery.data.items.map(({ slug, name }) => ({ slug, name }))
  const selectedScope = search.scope ?? "all"
  const selectedWorkspace = workspaces.find(
    (workspace) => workspace.slug === workspaceSlug,
  )
  let scopeLabel: string
  if (selectedScope === "all") {
    scopeLabel = t("audit.allScope")
  } else if (selectedScope === "instance") {
    scopeLabel = t("audit.instanceScope")
  } else {
    scopeLabel = selectedWorkspace?.name ?? workspaceSlug ?? selectedScope
  }
  const scopeFilter = (
    <Field>
      <FieldLabel htmlFor="audit-scope">{t("audit.scope")}</FieldLabel>
      <Select
        value={selectedScope}
        onValueChange={(value) => updateSearch(auditScopeChange(value ?? "all"))}
      >
        <SelectTrigger id="audit-scope" className="w-full min-w-0">
          <SelectValue>{scopeLabel}</SelectValue>
        </SelectTrigger>
        <SelectContent>
          <SelectGroup>
            <SelectItem value="all">{t("audit.allScope")}</SelectItem>
            <SelectItem value="instance">{t("audit.instanceScope")}</SelectItem>
            {workspaces.map((workspace) => (
              <SelectItem
                key={workspace.slug}
                value={`workspace:${workspace.slug}`}
              >
                {workspace.name}
              </SelectItem>
            ))}
          </SelectGroup>
        </SelectContent>
      </Select>
    </Field>
  )
  const projectItems = workspaceSlug
    ? projectsQuery.data?.items ?? []
    : allProjectQueries.flatMap((query) => query.data?.items ?? [])
  const projects = projectItems.map(({ id, key, name, archived_at }) => ({
    id,
    key,
    name,
    archived: Boolean(archived_at),
  }))

  return (
    <AuditLogView
      scopeKey={`godmode:${search.scope ?? "all"}`}
      description={t("audit.godDescription")}
      projects={projects}
      projectsLoading={Boolean(workspaceSlug) && projectsQuery.isLoading}
      workspaces={workspaces}
      source={source}
      search={search}
      updateSearch={updateSearch}
      clearFilters={clearFilters}
      scopeFilter={scopeFilter}
      exportScope={workspaceSlug ?? "instance"}
      includeWorkspaceInLocation={!search.scope}
    />
  )
}
