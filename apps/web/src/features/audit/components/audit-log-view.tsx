import { Fragment, useEffect, useMemo, useRef, useState } from "react"
import type { ReactNode } from "react"
import {
  ArrowDownIcon,
  ChevronDownIcon,
  ChevronRightIcon,
  ChevronUpIcon,
  DownloadIcon,
  ListFilterIcon,
  Loader2Icon,
  SettingsIcon,
  XIcon,
} from "lucide-react"
import { useTranslation } from "react-i18next"
import { cn } from "cn"

import { ApiError } from "@/api/client"
import type { AuditLog } from "@/api/endpoints/audit"
import { ErrorAlert, ErrorRetry } from "@/components/error-alert"
import { NotFound } from "@/components/not-found"
import { PageHeader } from "@/components/page-header"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Sheet, SheetClose, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { useIsMobile } from "@/hooks/use-mobile"
import { initials } from "@/lib/initials"

import { useAuditActors, useAuditExport, useAuditLogs, type AuditDataSource } from "../hooks/use-audit"
import {
  auditFiltersFromSearch,
  auditGrantDetails,
  auditTargetName,
  auditTimeParts,
  auditWorkspaceFromScope,
  formatAuditDate,
  groupAuditRequests,
  mergeAuditPages,
  shortAuditId,
  type AuditSearch,
} from "../audit-utils"
import { AuditDiff } from "./audit-diff"
import { AuditFilters } from "./audit-filters"
import { CopyRequestId } from "./copy-request-id"

function actorName(
  record: AuditLog,
  names: Record<string, string>,
  t: ReturnType<typeof useTranslation>["t"],
): string {
  if (record.actor_type === "system") return t("audit.system")
  if (record.actor_id) {
    return names[record.actor_id] ?? shortAuditId(record.actor_id)
  }
  return t(`audit.actorTypes.${record.actor_type}`)
}

function auditGroupLead(records: AuditLog[]): AuditLog {
  const priority: AuditLog["resource_type"][] = [
    "workspace",
    "role",
    "workspace_membership",
    "project",
    "project_membership",
    "user",
    "role_grant",
  ]
  for (const resourceType of priority) {
    const record = records.find((item) => item.resource_type === resourceType)
    if (record) return record
  }
  return records[0]
}

export function AuditLogView({
  scopeKey,
  description,
  projects = [],
  projectsLoading = false,
  workspaces = [],
  source,
  search,
  updateSearch,
  clearFilters,
  scopeFilter,
  exportScope,
  includeWorkspaceInLocation = false,
}: {
  scopeKey: string
  description: string
  projects?: { id: string; key: string; name: string; archived?: boolean }[]
  projectsLoading?: boolean
  workspaces?: { slug: string; name: string }[]
  source: AuditDataSource
  search: AuditSearch
  updateSearch: (patch: Partial<AuditSearch>) => void
  clearFilters: () => void
  scopeFilter?: ReactNode
  exportScope: string
  includeWorkspaceInLocation?: boolean
}) {
  const { t, i18n } = useTranslation()
  const isMobile = useIsMobile()
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set())
  const [opened, setOpened] = useState<AuditLog | null>(null)
  const [filterRevision, setFilterRevision] = useState(0)
  const searchSignature = JSON.stringify(search)
  const lastSearchSignature = useRef(searchSignature)
  const filters = auditFiltersFromSearch(search)
  const logs = useAuditLogs(scopeKey, filters, source, filterRevision)
  const actors = useAuditActors(scopeKey, source)
  const exporter = useAuditExport(source, filters, exportScope)
  const merged = useMemo(
    () => mergeAuditPages(logs.data?.pages ?? []),
    [logs.data?.pages],
  )
  const groups = useMemo(
    () => groupAuditRequests(merged.items),
    [merged.items],
  )
  const currentActorName = opened ? actorName(opened, merged.names, t) : ""
  useEffect(() => {
    if (lastSearchSignature.current !== searchSignature) {
      lastSearchSignature.current = searchSignature
      setFilterRevision((revision) => revision + 1)
    }
  }, [searchSignature])
  const changeFilters = (patch: Partial<AuditSearch>) => {
    const nextSearch = { ...search, ...patch }
    lastSearchSignature.current = JSON.stringify(nextSearch)
    setFilterRevision((revision) => revision + 1)
    updateSearch(patch)
  }
  const clearAllFilters = () => {
    lastSearchSignature.current = JSON.stringify({})
    setFilterRevision((revision) => revision + 1)
    clearFilters()
  }
  const activeFilters = Object.values(search).some(Boolean)
  // A workspace scope shows the project filter while its project list loads.
  const showProjectFilter = scopeFilter
    ? Boolean(auditWorkspaceFromScope(search.scope))
    : projects.length > 0
  const actorError = actors.error
  const logError = logs.error
  const projectName = (record: AuditLog) => {
    if (!record.project_id) return undefined
    return projects.find((project) => project.id === record.project_id)?.name
      ?? merged.names[record.project_id]
      ?? shortAuditId(record.project_id)
  }
  const locationName = (record: AuditLog) => {
    if (!record.workspace_id) return t("audit.instanceLevel")
    if (includeWorkspaceInLocation) {
      const workspace = merged.names[record.workspace_id] ?? shortAuditId(record.workspace_id)
      const project = record.project_id
        ? projects.find((item) => item.id === record.project_id)?.key
          ?? merged.names[record.project_id]
          ?? shortAuditId(record.project_id)
        : undefined
      return project ? `${workspace} / ${project}` : workspace
    }
    if (!record.project_id) return t("audit.resourceTypes.workspace")
    return projects.find((project) => project.id === record.project_id)?.key
      ?? merged.names[record.project_id]
      ?? shortAuditId(record.project_id)
  }
  const groupLocation = (records: AuditLog[]) => {
    const orderedRecords = [
      ...records.filter((record) => !record.project_id),
      ...records.filter((record) => record.project_id),
    ]
    const locations = [...new Set(orderedRecords.map(locationName))]
    const firstLocations = locations.slice(0, 2)
    return {
      label: locations.length > 2
        ? t("audit.moreLocations", { first: firstLocations.join(", "), count: locations.length - 2 })
        : locations.join(", "),
      title: locations.join(", "),
    }
  }
  const actionLabel = (record: AuditLog) =>
    t(`audit.actions.${record.resource_type}.${record.action}`, { defaultValue: record.action })
  const recordTitle = (record: AuditLog) => {
    const grant = auditGrantDetails(record)
    if (grant) {
      const resource = t(`roles.resources.${grant.resource}`, {
        defaultValue: grant.resource,
      })
      const action = t(`roles.actions.${grant.action}`, {
        defaultValue: grant.action,
      })
      const role = auditTargetName(record, merged.names)
      const permission = `${resource}: ${action}`
      return role ? `${permission} (${role})` : permission
    }
    const target = auditTargetName(record, merged.names)
    return target
      ? `${t(`audit.resourceTypes.${record.resource_type}`, { defaultValue: record.resource_type })}: ${target}`
      : t(`audit.resourceTypes.${record.resource_type}`, { defaultValue: record.resource_type })
  }
  const recordSubject = (record: AuditLog) =>
    record.resource_type === "role_grant"
      ? recordTitle(record)
      : auditTargetName(record, merged.names) ?? recordTitle(record)
  const timeLabel = (record: AuditLog) =>
    new Intl.DateTimeFormat(i18n.language, {
      dateStyle: "medium",
      timeStyle: "medium",
    }).format(new Date(record.occurred_at))
  const shortTimeLabel = (record: AuditLog) => {
    const parts = auditTimeParts(record.occurred_at, i18n.language)
    const day = parts.relativeDay ? t(`audit.${parts.relativeDay}`) : parts.date
    return `${day} ${parts.time}`
  }
  const onNext = () => {
    if (!logs.isFetchingNextPage) void logs.fetchNextPage()
  }
  const toggleGroup = (key: string) => {
    setExpanded((current) => {
      const next = new Set(current)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }
  const groupSummary = (group: (typeof groups)[number]) => {
    const lead = auditGroupLead(group.records)
    const isGroup = Boolean(lead.request_id && group.requestCount > 1)
    return {
      lead,
      isGroup,
      isExpanded: expanded.has(group.key),
      action: isGroup && group.records.every((record) => record.resource_type === "role_grant")
        ? t("audit.grantSetUpdate")
        : actionLabel(lead),
      target: auditTargetName(lead, merged.names)
        ?? t(`audit.resourceTypes.${lead.resource_type}`, { defaultValue: lead.resource_type }),
      location: groupLocation(group.records),
      recordsInDisplayOrder: [
        lead,
        ...group.records.filter((record) => record.id !== lead.id),
      ],
    }
  }
  const groupButton = (group: (typeof groups)[number], isExpanded: boolean) => (
    <Button
      variant="outline"
      size="xs"
      aria-expanded={isExpanded}
      onClick={() => toggleGroup(group.key)}
    >
      {t("audit.changesTogether", { count: group.requestCount })}
      {isExpanded
        ? <ChevronUpIcon data-icon="inline-end" />
        : <ChevronDownIcon data-icon="inline-end" />}
    </Button>
  )
  const openButton = (record: AuditLog) => (
    <Button
      variant="ghost"
      size="icon-sm"
      aria-label={t("audit.openRecord", { action: actionLabel(record), target: recordTitle(record) })}
      onClick={() => setOpened(record)}
    >
      <ChevronRightIcon />
    </Button>
  )

  if (logs.isError && logError instanceof ApiError && logError.status === 404) {
    return <NotFound />
  }
  if (actors.isError && actorError instanceof ApiError && actorError.status === 404) {
    return <NotFound />
  }
  if (logs.isLoading || actors.isLoading) return <Skeleton className="h-72 w-full" />
  if ((!logs.data && logs.isError) || actors.isError) {
    const error = logs.isError ? logError : actorError
    return (
      <div className="flex flex-col items-start gap-3">
        <ErrorAlert error={error} />
        <Button
          variant="outline"
          onClick={() => {
            if (logs.isError) void logs.refetch()
            if (actors.isError) void actors.refetch()
          }}
        >
          {t("common.retry")}
        </Button>
      </div>
    )
  }
  const actorItems = actors.data ?? []
  const activeFilterChips: {
    key: string
    label: string
    clear: Partial<AuditSearch>
  }[] = []
  if (search.scope) {
    const workspaceSlug = auditWorkspaceFromScope(search.scope)
    const workspaceName = workspaces.find((workspace) => workspace.slug === workspaceSlug)?.name
    activeFilterChips.push({
      key: "scope",
      label: `${t("audit.scope")}: ${search.scope === "instance"
        ? t("audit.instanceScope")
        : workspaceName ?? workspaceSlug}`,
      clear: { scope: undefined, project: undefined },
    })
  }
  if (search.actor_type) {
    const selectedActor = actorItems.find((actor) =>
      actor.actor_type === search.actor_type &&
      (actor.actor_type === "system" || actor.actor_id === search.actor_id),
    )
    activeFilterChips.push({
      key: "actor",
      label: `${t("audit.actor")}: ${selectedActor?.name ?? t(`audit.actorTypes.${search.actor_type}`)}`,
      clear: { actor_type: undefined, actor_id: undefined },
    })
  }
  if (search.resource_type) {
    activeFilterChips.push({
      key: "resource_type",
      label: `${t("audit.resourceType")}: ${t(`audit.resourceTypes.${search.resource_type}`)}`,
      clear: { resource_type: undefined },
    })
  }
  if (search.project) {
    const selectedProject = projects.find((project) => project.key === search.project)
    let projectText = search.project
    if (selectedProject) {
      projectText = selectedProject.archived
        ? `${selectedProject.key} · ${t("audit.archivedProject")}`
        : selectedProject.key
    }
    activeFilterChips.push({
      key: "project",
      label: `${t("audit.project")}: ${projectText}`,
      clear: { project: undefined },
    })
  }
  if (search.from || search.to) {
    const dates = [search.from, search.to].filter((date): date is string => Boolean(date))
    activeFilterChips.push({
      key: "date",
      label: `${t("audit.dateRange")}: ${dates
        .map((date) => formatAuditDate(date, i18n.language))
        .join(" – ")}`,
      clear: { from: undefined, to: undefined },
    })
  }
  if (search.request_id) {
    activeFilterChips.push({
      key: "request_id",
      label: `${t("audit.requestId")}: ${shortAuditId(search.request_id)}`,
      clear: { request_id: undefined },
    })
  }

  return (
    <div className="flex min-w-0 flex-col gap-6">
      <PageHeader title={t("workspaceNav.audit")} description={description}>
        <Button
          variant="outline"
          disabled={exporter.exporting}
          onClick={() => void exporter.exportCsv()}
        >
          {exporter.exporting ? (
            <Loader2Icon data-icon="inline-start" className="animate-spin" />
          ) : (
            <DownloadIcon data-icon="inline-start" />
          )}
          {exporter.exporting ? t("audit.exporting") : t("audit.exportCsv")}
        </Button>
      </PageHeader>
      <div className="flex min-w-0 flex-col gap-3">
        {isMobile ? (
          <Collapsible className="flex flex-col gap-3">
            <CollapsibleTrigger render={<Button variant="outline" className="w-full justify-start" />}>
              <ListFilterIcon data-icon="inline-start" />
              {t("audit.filters")}
              {activeFilterChips.length > 0 && ` (${activeFilterChips.length})`}
              <ChevronDownIcon data-icon="inline-end" className="ml-auto" />
            </CollapsibleTrigger>
            <CollapsibleContent>
              <AuditFilters
                search={search}
                actors={actorItems}
                projects={projects}
                projectsLoading={projectsLoading}
                scopeFilter={scopeFilter}
                showProjectFilter={showProjectFilter}
                updateSearch={changeFilters}
                t={t}
                language={i18n.language}
              />
            </CollapsibleContent>
          </Collapsible>
        ) : (
          <AuditFilters
            search={search}
            actors={actorItems}
            projects={projects}
            projectsLoading={projectsLoading}
            scopeFilter={scopeFilter}
            showProjectFilter={showProjectFilter}
            updateSearch={changeFilters}
            t={t}
            language={i18n.language}
          />
        )}
        {activeFilters && (
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label={t("audit.activeFilters")}>
            {activeFilterChips.map((filter) => (
              <Button
                key={filter.key}
                variant="secondary"
                size="xs"
                className="max-w-full whitespace-normal break-words"
                aria-label={t("audit.removeFilter", { filter: filter.label })}
                onClick={() => changeFilters(filter.clear)}
              >
                {filter.label}
                <XIcon data-icon="inline-end" />
              </Button>
            ))}
            <Button variant="ghost" size="xs" onClick={clearAllFilters}>
              {t("audit.clearFilters")}
            </Button>
          </div>
        )}
      </div>
      {merged.items.length === 0 ? (
        <Empty>
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <ArrowDownIcon />
            </EmptyMedia>
            <EmptyTitle>{t(activeFilters ? "audit.noMatchesTitle" : "audit.emptyTitle")}</EmptyTitle>
            <EmptyDescription>
              {t(activeFilters ? "audit.noMatchesDescription" : "audit.emptyDescription")}
            </EmptyDescription>
          </EmptyHeader>
          {activeFilters && (
            <Button variant="outline" onClick={clearAllFilters}>{t("audit.clearFilters")}</Button>
          )}
        </Empty>
      ) : (
        <div className="flex min-w-0 flex-col gap-4">
          <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
            <ArrowDownIcon />
            {t("audit.newestFirst")}
          </p>
          <div className={cn("hidden min-w-0 md:block", logs.isPlaceholderData && "opacity-60")}>
            <Table className="table-fixed">
              <TableHeader>
                <TableRow>
                  <TableHead className="w-28" aria-sort="descending">{t("audit.table.time")}</TableHead>
                  <TableHead className="w-44">{t("audit.table.who")}</TableHead>
                  <TableHead className="w-44">{t("audit.table.what")}</TableHead>
                  <TableHead>{t("audit.table.on")}</TableHead>
                  <TableHead className="w-72">{t("audit.table.where")}</TableHead>
                  <TableHead className="w-44">
                    <span className="sr-only">{t("audit.table.actions")}</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody
                data-audit-list
                aria-busy={logs.isPlaceholderData}
              >
                {groups.map((group) => {
                  const {
                    lead,
                    isGroup,
                    isExpanded,
                    action,
                    target,
                    location,
                    recordsInDisplayOrder,
                  } = groupSummary(group)
                  return (
                    <Fragment key={group.key}>
                      <TableRow data-audit-row>
                        <TableCell className="text-xs tabular-nums text-muted-foreground">
                          <time dateTime={lead.occurred_at} title={timeLabel(lead)}>
                            {shortTimeLabel(lead)}
                          </time>
                        </TableCell>
                        <TableCell className="whitespace-normal">
                          <div className="flex min-w-0 items-center gap-2">
                            <Avatar size="sm">
                              <AvatarFallback>
                                {lead.actor_type === "system"
                                  ? <SettingsIcon aria-hidden="true" />
                                  : initials(actorName(lead, merged.names, t))}
                              </AvatarFallback>
                            </Avatar>
                            <span className="min-w-0 break-words">{actorName(lead, merged.names, t)}</span>
                          </div>
                        </TableCell>
                        <TableCell>
                          <span className="font-medium">{action}</span>
                        </TableCell>
                        <TableCell className="min-w-40 whitespace-normal break-words">{target}</TableCell>
                        <TableCell className="whitespace-normal break-words text-muted-foreground" title={location.title}>
                          {location.label}
                        </TableCell>
                        <TableCell className="w-44 text-right">
                          {isGroup ? groupButton(group, isExpanded) : openButton(lead)}
                        </TableCell>
                      </TableRow>
                      {isGroup && isExpanded && (
                        <>
                          <TableRow data-audit-group-summary>
                            <TableCell colSpan={2} />
                            <TableCell colSpan={4}>
                              <div className="rounded-lg bg-muted/50 p-3">
                                <p className="text-sm text-muted-foreground">
                                  {t("audit.oneSave", {
                                    time: auditTimeParts(lead.occurred_at, i18n.language).time,
                                    count: group.requestCount,
                                  })}
                                </p>
                              </div>
                            </TableCell>
                          </TableRow>
                          {recordsInDisplayOrder.map((record) => (
                            <TableRow key={record.id} data-audit-group-record>
                              <TableCell colSpan={2} />
                              <TableCell className="whitespace-normal break-words">
                                {actionLabel(record)}
                              </TableCell>
                              <TableCell className="min-w-0 whitespace-normal break-words">
                                {recordSubject(record)}
                              </TableCell>
                              <TableCell className="whitespace-normal break-words text-muted-foreground">
                                {locationName(record)}
                              </TableCell>
                              <TableCell className="text-right">{openButton(record)}</TableCell>
                            </TableRow>
                          ))}
                        </>
                      )}
                    </Fragment>
                  )
                })}
              </TableBody>
            </Table>
          </div>
          <ul
            className={cn("flex min-w-0 flex-col md:hidden", logs.isPlaceholderData && "opacity-60")}
            data-audit-list
            aria-busy={logs.isPlaceholderData}
          >
            {groups.map((group) => {
              const {
                lead,
                isGroup,
                isExpanded,
                action,
                target,
                location,
                recordsInDisplayOrder,
              } = groupSummary(group)
              return (
                <li key={group.key} data-audit-row className="flex min-w-0 flex-col gap-2 border-b py-3 last:border-0">
                  <div className="flex min-w-0 items-start justify-between gap-2">
                    <div className="grid min-w-0 gap-1">
                      <span className="font-medium">{action}</span>
                      <span className="min-w-0 break-words">{target}</span>
                      <span className="flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-1 text-xs text-muted-foreground">
                        <Avatar size="sm">
                          <AvatarFallback>
                            {lead.actor_type === "system"
                              ? <SettingsIcon aria-hidden="true" />
                              : initials(actorName(lead, merged.names, t))}
                          </AvatarFallback>
                        </Avatar>
                        <span className="min-w-0 break-words">
                          {actorName(lead, merged.names, t)}&nbsp;<span aria-hidden>·</span>
                        </span>
                        <span className="whitespace-nowrap">
                          <time dateTime={lead.occurred_at} title={timeLabel(lead)}>
                            {shortTimeLabel(lead)}
                          </time>
                          &nbsp;<span aria-hidden>·</span>
                        </span>
                        <span className="min-w-0 break-words" title={location.title}>{location.label}</span>
                      </span>
                    </div>
                    {isGroup ? groupButton(group, isExpanded) : openButton(lead)}
                  </div>
                  {isGroup && isExpanded && (
                    <div className="flex min-w-0 flex-col gap-2 rounded-lg bg-muted/50 p-3">
                      <p className="text-sm text-muted-foreground">
                        {t("audit.oneSave", {
                          time: auditTimeParts(lead.occurred_at, i18n.language).time,
                          count: group.requestCount,
                        })}
                      </p>
                      <ul className="flex min-w-0 flex-col gap-1">
                        {recordsInDisplayOrder.map((record) => (
                          <li key={record.id} data-audit-group-record className="flex min-w-0 items-start justify-between gap-2 border-t py-2">
                            <span className="min-w-0 break-words">
                              <span className="font-medium">{actionLabel(record)}</span>
                              <span className="text-muted-foreground">
                                {" · "}
                                {recordTitle(record)}
                                {" · "}
                                {locationName(record)}
                              </span>
                            </span>
                            {openButton(record)}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
          {logs.isFetchNextPageError && (
            <ErrorRetry error={logError} onRetry={onNext} />
          )}
          {logs.hasNextPage && (
            <div className="flex justify-center">
              <Button variant="outline" onClick={onNext} disabled={logs.isFetchingNextPage}>
                {logs.isFetchingNextPage ? t("audit.loadingMore") : t("audit.loadMore")}
              </Button>
            </div>
          )}
          {!logs.hasNextPage && (
            <p className="text-center text-sm text-muted-foreground" role="status">
              {t("audit.endOfList")}
            </p>
          )}
        </div>
      )}
      <Sheet open={!!opened} onOpenChange={(open) => !open && setOpened(null)}>
        <SheetContent showCloseButton={false} className="data-[side=right]:w-full data-[side=right]:sm:max-w-2xl">
          {opened && (
            <>
              <SheetHeader className="pr-12">
                <SheetTitle>{actionLabel(opened)}</SheetTitle>
                <SheetDescription className="break-words">{recordTitle(opened)}</SheetDescription>
              </SheetHeader>
              {opened.request_id && opened.request_count > 1 && (
                <div className="flex flex-col items-start gap-3 rounded-lg bg-muted/50 p-4 sm:flex-row sm:items-center sm:justify-between">
                  <p className="text-sm text-muted-foreground">
                    {t("audit.requestGroupSummary", {
                      time: auditTimeParts(opened.occurred_at, i18n.language).time,
                      count: opened.request_count,
                    })}
                  </p>
                  <Button
                    variant="outline"
                    onClick={() => {
                      changeFilters({ request_id: opened.request_id ?? undefined })
                      setOpened(null)
                    }}
                  >
                    {t("audit.viewRequestGroup")}
                  </Button>
                </div>
              )}
              <div className="flex min-h-0 flex-1 flex-col gap-6 overflow-y-auto px-4 pb-4">
                <section className="flex flex-col gap-3">
                  <h3 className="font-medium">{t("audit.changes")}</h3>
                  <AuditDiff record={opened} names={merged.names} t={t} language={i18n.language} />
                </section>
                <section className="flex flex-col gap-3">
                  <h3 className="font-medium">{t("audit.source")}</h3>
                  <dl className="grid min-w-0 grid-cols-[auto_minmax(0,1fr)] items-start gap-x-4 gap-y-2 break-words">
                    <dt className="text-muted-foreground">{t("audit.actor")}</dt>
                    <dd className="min-w-0 break-words">{currentActorName}</dd>
                    <dt className="text-muted-foreground">{t("audit.time")}</dt>
                    <dd>{timeLabel(opened)}</dd>
                    <dt className="text-muted-foreground">{t("audit.location")}</dt>
                    <dd className="min-w-0 break-words">
                      {opened.workspace_id
                        ? merged.names[opened.workspace_id] ?? shortAuditId(opened.workspace_id)
                        : t("audit.instance")}
                      {projectName(opened) && ` · ${projectName(opened)}`}
                    </dd>
                    <dt className="text-muted-foreground">{t("audit.resourceType")}</dt>
                    <dd><Badge variant="outline">{t(`audit.resourceTypes.${opened.resource_type}`, { defaultValue: opened.resource_type })}</Badge></dd>
                    <dt className="text-muted-foreground">{t("audit.ip")}</dt>
                    <dd>{opened.ip ?? t("audit.notAvailable")}</dd>
                    <dt className="text-muted-foreground">{t("audit.userAgent")}</dt>
                    <dd className="min-w-0 break-all text-xs">{opened.user_agent ?? t("audit.notAvailable")}</dd>
                    <dt className="text-muted-foreground">{t("audit.requestId")}</dt>
                    <dd className="min-w-0">
                      {opened.request_id
                        ? <CopyRequestId requestId={opened.request_id} t={t} />
                        : t("audit.notAvailable")}
                    </dd>
                  </dl>
                </section>
              </div>
            </>
          )}
          <SheetClose
            render={
              <Button
                variant="ghost"
                size="icon-sm"
                className="absolute top-3 right-3"
                aria-label={t("common.close")}
              />
            }
          >
            <XIcon />
          </SheetClose>
        </SheetContent>
      </Sheet>
    </div>
  )
}
