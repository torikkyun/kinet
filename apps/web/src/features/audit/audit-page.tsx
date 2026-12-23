import { Fragment, useEffect, useMemo, useRef, useState } from "react"
import type { ReactNode } from "react"
import { useNavigate, useSearch } from "@tanstack/react-router"
import {
  ArrowDownIcon,
  CheckIcon,
  ChevronDownIcon,
  ChevronRightIcon,
  ChevronUpIcon,
  CopyIcon,
  DownloadIcon,
  ListFilterIcon,
  Loader2Icon,
  SettingsIcon,
  XIcon,
} from "lucide-react"
import { enUS, vi } from "react-day-picker/locale"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { cn } from "cn"

import { ApiError } from "@/api/client"
import {
  listWorkspaceAuditActors,
  exportWorkspaceAuditLogs,
  listWorkspaceAuditLogs,
  type AuditActor,
  type AuditLog,
  type AuditLogFilters,
} from "@/api/endpoints/audit"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { ErrorAlert } from "@/components/error-alert"
import { NotFound } from "@/components/not-found"
import { PageHeader } from "@/components/page-header"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Calendar } from "@/components/ui/calendar"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Field, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Sheet, SheetClose, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { useCurrentWorkspace } from "@/hooks/use-current-workspace"
import { useIsMobile } from "@/hooks/use-mobile"
import { useProjects } from "@/hooks/use-projects"
import { initials } from "@/lib/initials"

import { useAuditActors, useAuditExport, useAuditLogs, type AuditDataSource } from "./hooks/use-audit"
import {
  AUDIT_RESOURCE_TYPES,
  auditDiffChanges,
  auditDatePresetRange,
  auditFiltersFromSearch,
  formatAuditDate,
  auditGrantDetails,
  auditTimeParts,
  auditTargetName,
  auditWorkspaceFromScope,
  displayAuditValue,
  groupAuditRequests,
  localDateValue,
  mergeAuditPages,
  shortAuditId,
  type AuditSearch,
} from "./audit-utils"

function actorKey(actor: AuditActor): string {
  return `${actor.actor_type}:${actor.actor_id ?? ""}`
}

function actorOptionName(
  actor: AuditActor,
  t: ReturnType<typeof useTranslation>["t"],
): string {
  if (actor.actor_type === "system") return t("audit.system")
  return actor.name || (actor.actor_id
    ? shortAuditId(actor.actor_id)
    : t(`audit.actorTypes.${actor.actor_type}`))
}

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

function localDate(value?: string): Date | undefined {
  if (!value) return undefined
  const [year, month, day] = value.split("-").map(Number)
  return new Date(year, month - 1, day)
}

function auditFieldLabel(
  field: string,
  t: ReturnType<typeof useTranslation>["t"],
): string {
  const fallback = field
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ")
  return t(`audit.fields.${field}`, { defaultValue: fallback })
}

const ISO_DATE_TIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/

function auditDiffValue(
  record: AuditLog,
  field: string,
  value: unknown,
  names: Record<string, string>,
  t: ReturnType<typeof useTranslation>["t"],
  language: string,
): string {
  if (record.resource_type === "role_grant") {
    if (field === "scope" && typeof value === "string") {
      return t(`roles.scopes.${value}`, { defaultValue: value })
    }
    if (field === "field_groups") {
      if (value === null) return t("roles.noFieldGroups")
      if (Array.isArray(value)) {
        if (value.length === 0) return t("roles.allFieldGroups")
        return value.map((group) =>
          typeof group === "string"
            ? t(`roles.fieldGroups.${group}`, { defaultValue: group })
              : displayAuditValue(group, names, t("audit.emptyValue")),
        ).join(", ")
      }
    }
  }
  if (
    field.endsWith("_at") &&
    typeof value === "string" &&
    ISO_DATE_TIME.test(value) &&
    !Number.isNaN(Date.parse(value))
  ) {
    return new Intl.DateTimeFormat(language, { dateStyle: "medium", timeStyle: "medium" }).format(new Date(value))
  }
  if (typeof value === "boolean") {
    return t(value ? "audit.yes" : "audit.no")
  }
  if (field === "status" && typeof value === "string") {
    return t(`audit.userStatuses.${value}`, { defaultValue: value })
  }
  return displayAuditValue(value, names, t("audit.emptyValue"), field)
}

function AuditDiffValue({
  value,
  t,
}: {
  value: string
  t: ReturnType<typeof useTranslation>["t"]
}) {
  const [expanded, setExpanded] = useState(false)
  const expandable = value.length > 160

  return (
    <div className="flex min-w-0 flex-col items-start">
      <span className={cn("max-w-full break-words whitespace-pre-wrap", expandable && !expanded && "line-clamp-4")}>
        {value}
      </span>
      {expandable && (
        <Button
          variant="link"
          size="sm"
          className="h-auto p-0"
          aria-expanded={expanded}
          onClick={() => setExpanded(!expanded)}
        >
          {t(expanded ? "audit.collapseValue" : "audit.expandValue")}
        </Button>
      )}
    </div>
  )
}

function CopyRequestId({
  requestId,
  t,
}: {
  requestId: string
  t: ReturnType<typeof useTranslation>["t"]
}) {
  const [copied, setCopied] = useState(false)

  const copyRequestId = async () => {
    try {
      await navigator.clipboard.writeText(requestId)
      setCopied(true)
      toast.success(t("audit.requestIdCopied"))
    } catch {
      toast.error(t("audit.requestIdCopyFailed"))
    }
  }

  return (
    <div className="flex min-w-0 flex-col items-start gap-2">
      <code className="break-all font-mono text-xs">{requestId}</code>
      <Button variant="outline" size="sm" onClick={() => void copyRequestId()}>
        {copied
          ? <CheckIcon data-icon="inline-start" />
          : <CopyIcon data-icon="inline-start" />}
        {t("audit.copyRequestId")}
      </Button>
    </div>
  )
}

function AuditDiff({
  record,
  names,
  t,
  language,
}: {
  record: AuditLog
  names: Record<string, string>
  t: ReturnType<typeof useTranslation>["t"]
  language: string
}) {
  const changes = auditDiffChanges(record)
  const created = record.action === "create" || record.action === "register"
  const deleted = record.action === "delete"
  if (changes.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("audit.noDiff")}</p>
  }
  return (
    <Table className="table-fixed">
      <TableHeader>
        <TableRow>
          <TableHead className="w-32">{t("audit.field")}</TableHead>
          {!created && <TableHead>{deleted ? t("audit.beforeDelete") : t("audit.before")}</TableHead>}
          {!deleted && <TableHead>{created ? t("audit.value") : t("audit.after")}</TableHead>}
        </TableRow>
      </TableHeader>
      <TableBody>
        {changes.map(([field, change]) => (
          <TableRow key={field}>
            <TableHead scope="row" className="h-auto break-words py-2 align-top whitespace-normal">
              {auditFieldLabel(field, t)}
            </TableHead>
            {!created && (
              <TableCell className="max-w-0 break-words py-2 align-top">
                <AuditDiffValue
                  value={auditDiffValue(record, field, change.before, names, t, language)}
                  t={t}
                />
              </TableCell>
            )}
            {!deleted && (
              <TableCell className="max-w-0 break-words py-2 align-top">
                <AuditDiffValue
                  value={auditDiffValue(record, field, change.after, names, t, language)}
                  t={t}
                />
              </TableCell>
            )}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

function AuditDateFilter({
  search,
  updateSearch,
  t,
  language,
}: {
  search: AuditSearch
  updateSearch: (patch: Partial<AuditSearch>) => void
  t: ReturnType<typeof useTranslation>["t"]
  language: string
}) {
  const from = localDate(search.from)
  const to = localDate(search.to)
  const locale = language.startsWith("vi") ? vi : enUS
  let dateLabel = t("audit.allDates")
  if (search.from) {
    dateLabel = formatAuditDate(search.from, language)
    if (search.to) {
      dateLabel += ` – ${formatAuditDate(search.to, language)}`
    }
  }
  const presets = (["today", "last7Days", "last30Days"] as const).map((preset) => ({
    preset,
    range: auditDatePresetRange(preset),
  }))

  return (
    <Field>
      <FieldLabel htmlFor="audit-date">{t("audit.dateRange")}</FieldLabel>
      <Popover>
        <PopoverTrigger render={<Button id="audit-date" variant="outline" className="justify-between font-normal" />}>
          <span className="truncate">{dateLabel}</span>
          <ChevronDownIcon data-icon="inline-end" />
        </PopoverTrigger>
        <PopoverContent align="start" className="w-auto p-0" aria-label={t("audit.dateRange")}>
          <div className="flex flex-wrap gap-2 p-2 pb-0">
            {presets.map(({ preset, range }) => (
              <Button
                key={preset}
                variant={search.from === range.from && search.to === range.to ? "secondary" : "outline"}
                size="sm"
                onClick={() => updateSearch(range)}
              >
                {t(`audit.${preset}`)}
              </Button>
            ))}
          </div>
          <Calendar
            mode="range"
            locale={locale}
            selected={from ? { from, to } : undefined}
            defaultMonth={from ?? new Date()}
            disabled={{ after: new Date() }}
            onSelect={(range) => updateSearch({
              from: range?.from ? localDateValue(range.from) : undefined,
              to: range?.to ? localDateValue(range.to) : undefined,
            })}
          />
          <div className="flex justify-end p-2 pt-0">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => updateSearch({ from: undefined, to: undefined })}
            >
              {t("audit.clearDate")}
            </Button>
          </div>
        </PopoverContent>
      </Popover>
    </Field>
  )
}

function AuditFilters({
  search,
  actors,
  projects,
  projectsLoading,
  scopeFilter,
  showProjectFilter,
  updateSearch,
  t,
  language,
}: {
  search: AuditSearch
  actors: AuditActor[]
  projects: { id: string; key: string; name: string; archived?: boolean }[]
  projectsLoading: boolean
  scopeFilter?: ReactNode
  showProjectFilter: boolean
  updateSearch: (patch: Partial<AuditSearch>) => void
  t: ReturnType<typeof useTranslation>["t"]
  language: string
}) {
  const actorSelected = actors.find((actor) =>
    !actor.actor_id
      ? search.actor_type === actor.actor_type
      : search.actor_type === actor.actor_type && search.actor_id === actor.actor_id,
  )
  const projectSelected = projects.find((project) => project.key === search.project)
  const projectLabel = (project: (typeof projects)[number]) =>
    `${project.key} · ${project.name}${project.archived ? ` · ${t("audit.archivedProject")}` : ""}`
  const gridColumns = scopeFilter && showProjectFilter
    ? "xl:grid-cols-6"
    : "xl:grid-cols-5"
  return (
    <div className={`grid grid-cols-1 gap-3 md:grid-cols-3 ${gridColumns}`}>
      {scopeFilter}
      <Field>
        <FieldLabel htmlFor="audit-actor">{t("audit.actor")}</FieldLabel>
        <Select
          value={actorSelected ? actorKey(actorSelected) : "all"}
          onValueChange={(value) => {
            const selected = actors.find((actor) => actorKey(actor) === value)
            updateSearch(selected
              ? { actor_type: selected.actor_type, actor_id: selected.actor_id ?? undefined }
              : { actor_type: undefined, actor_id: undefined })
          }}
        >
          <SelectTrigger id="audit-actor">
            <SelectValue>
              {actorSelected ? actorOptionName(actorSelected, t) : t("audit.allActors")}
            </SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="all">{t("audit.allActors")}</SelectItem>
              {actors.map((actor) => (
                <SelectItem key={actorKey(actor)} value={actorKey(actor)}>
                  {actorOptionName(actor, t)}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </Field>
      <Field>
        <FieldLabel htmlFor="audit-resource">{t("audit.resourceType")}</FieldLabel>
        <Select
          value={search.resource_type ?? "all"}
          onValueChange={(value) => {
            const resourceType = AUDIT_RESOURCE_TYPES.find((type) => type === value)
            updateSearch({ resource_type: resourceType })
          }}
        >
          <SelectTrigger id="audit-resource">
            <SelectValue>
              {search.resource_type
                ? t(`audit.resourceTypes.${search.resource_type}`)
                : t("audit.allResourceTypes")}
            </SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="all">{t("audit.allResourceTypes")}</SelectItem>
              {AUDIT_RESOURCE_TYPES.map((type) => (
                <SelectItem key={type} value={type}>{t(`audit.resourceTypes.${type}`)}</SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </Field>
      {showProjectFilter && (
        <Field>
          <FieldLabel htmlFor="audit-project">{t("audit.project")}</FieldLabel>
          <Select
            value={search.project ?? "all"}
            disabled={projectsLoading || projects.length === 0}
            onValueChange={(value) => updateSearch({ project: !value || value === "all" ? undefined : value })}
          >
            <SelectTrigger id="audit-project">
              <SelectValue>
                {projectSelected
                  ? projectLabel(projectSelected)
                  : search.project ?? t("audit.allProjects")}
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="all">{t("audit.allProjects")}</SelectItem>
                {projects.map((project) => (
                  <SelectItem key={project.id} value={project.key}>
                    {projectLabel(project)}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </Field>
      )}
      <AuditDateFilter
        search={search}
        updateSearch={updateSearch}
        t={t}
        language={language}
      />
      <Field>
        <FieldLabel htmlFor="audit-request">{t("audit.requestId")}</FieldLabel>
        <Input
          id="audit-request"
          defaultValue={search.request_id}
          key={search.request_id ?? ""}
          placeholder={t("audit.requestPlaceholder")}
          onBlur={(event) => {
            const value = event.currentTarget.value.trim()
            if (value !== (search.request_id ?? "")) {
              updateSearch({ request_id: value || undefined })
            }
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              const value = event.currentTarget.value.trim()
              updateSearch({ request_id: value || undefined })
            }
          }}
        />
      </Field>
    </div>
  )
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
    activeFilterChips.push({
      key: "project",
      label: `${t("audit.project")}: ${selectedProject
        ? `${selectedProject.key}${selectedProject.archived ? ` · ${t("audit.archivedProject")}` : ""}`
        : search.project}`,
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
            <div className="flex flex-col items-start gap-3">
              <ErrorAlert error={logError} />
              <Button variant="outline" onClick={onNext}>{t("common.retry")}</Button>
            </div>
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
  if (projectsQuery.isLoading) return <Skeleton className="h-72 w-full" />
  if (projectsQuery.isError) {
    return (
      <div className="flex flex-col items-start gap-3">
        <ErrorAlert error={projectsQuery.error} />
        <Button variant="outline" onClick={() => void projectsQuery.refetch()}>{t("common.retry")}</Button>
      </div>
    )
  }
  if (!projectsQuery.data) return <Skeleton className="h-72 w-full" />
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
      description={t("audit.workspaceDescription", { workspace: workspace.name })}
      projects={projects}
      source={source}
      search={search}
      updateSearch={updateSearch}
      clearFilters={clearFilters}
      exportScope={workspace.slug}
    />
  )
}
