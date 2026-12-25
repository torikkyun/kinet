import type {
  AuditActorType,
  AuditLog,
  AuditLogFilters,
  AuditLogList,
  AuditResourceType,
} from "@/api/endpoints/audit"

export const AUDIT_RESOURCE_TYPES = [
  "user",
  "workspace",
  "project",
  "role",
  "role_grant",
  "workspace_membership",
  "project_membership",
  "instance_settings",
  "smtp_settings",
  "email_template",
] as const satisfies readonly AuditResourceType[]

export type AuditSearch = {
  actor_id?: string
  actor_type?: AuditActorType
  resource_type?: AuditResourceType
  project?: string
  scope?: AuditScope
  from?: string
  to?: string
  request_id?: string
}

type AuditScope = "instance" | `workspace:${string}`

const ACTOR_TYPES: readonly AuditActorType[] = ["user", "system", "agent"]
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/
const WORKSPACE_SCOPE_PATTERN = /^workspace:([a-z0-9-]{2,40})$/

function isAuditResourceType(value: unknown): value is AuditResourceType {
  return typeof value === "string" && AUDIT_RESOURCE_TYPES.some((type) => type === value)
}

function isActorType(value: unknown): value is AuditActorType {
  return typeof value === "string" && ACTOR_TYPES.some((type) => type === value)
}

function isLocalDate(value: unknown): value is string {
  if (typeof value !== "string" || !DATE_PATTERN.test(value)) return false
  const [year, month, day] = value.split("-").map(Number)
  const date = new Date(year, month - 1, day)
  return date.getFullYear() === year && date.getMonth() === month - 1 && date.getDate() === day
}

type AuditDatePreset = "today" | "last7Days" | "last30Days"

export function auditDatePresetRange(
  preset: AuditDatePreset,
  now = new Date(),
): Pick<AuditSearch, "from" | "to"> {
  const to = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const from = new Date(to)
  if (preset === "last7Days") from.setDate(from.getDate() - 6)
  if (preset === "last30Days") from.setDate(from.getDate() - 29)
  return { from: localDateValue(from), to: localDateValue(to) }
}

export function localDateValue(value: Date): string {
  return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, "0")}-${String(value.getDate()).padStart(2, "0")}`
}

// Counts the filters the mobile header reports; scope counts too, it is a filter the user set.
export function activeAuditFilterCount(search: AuditSearch): number {
  return [
    search.actor_type,
    search.resource_type,
    search.project,
    search.scope,
    search.from || search.to,
    search.request_id,
  ].filter(Boolean).length
}

export function validateAuditSearch(
  search: Record<string, unknown>,
): AuditSearch {
  const actorType = isActorType(search.actor_type) ? search.actor_type : undefined
  const actorId =
    typeof search.actor_id === "string" && UUID_PATTERN.test(search.actor_id)
      ? search.actor_id
      : undefined
  return {
    actor_type: actorType && (actorType !== "user" || actorId) ? actorType : undefined,
    actor_id: actorType === "system" ? undefined : actorId,
    resource_type: isAuditResourceType(search.resource_type)
      ? search.resource_type
      : undefined,
    project:
      typeof search.project === "string" && search.project.length > 0
        ? search.project
        : undefined,
    scope: undefined,
    from: isLocalDate(search.from) ? search.from : undefined,
    to: isLocalDate(search.to) ? search.to : undefined,
    request_id:
      typeof search.request_id === "string" && search.request_id.trim()
        ? search.request_id.trim()
        : undefined,
  }
}

export function validateGodAuditSearch(
  search: Record<string, unknown>,
): AuditSearch {
  const filters = validateAuditSearch(search)
  const scope = isAuditScope(search.scope) ? search.scope : undefined
  const workspace = auditWorkspaceFromScope(scope)

  return {
    ...filters,
    project: workspace ? filters.project : undefined,
    scope,
  }
}

function isAuditScope(value: unknown): value is AuditScope {
  return value === "instance" ||
    (typeof value === "string" && WORKSPACE_SCOPE_PATTERN.test(value))
}

export function auditWorkspaceFromScope(scope?: AuditScope): string | undefined {
  const match = scope?.match(WORKSPACE_SCOPE_PATTERN)
  return match?.[1]
}

export function auditScopeChange(scope: string): Partial<AuditSearch> {
  return {
    scope: scope === "all" || !isAuditScope(scope) ? undefined : scope,
    project: undefined,
  }
}

function localDayStart(value: string): Date {
  const [year, month, day] = value.split("-").map(Number)
  return new Date(year, month - 1, day)
}

export function localDayBounds(
  from?: string,
  to?: string,
): Pick<AuditLogFilters, "occurred_from" | "occurred_to"> {
  const bounds: Pick<AuditLogFilters, "occurred_from" | "occurred_to"> = {}
  if (from && isLocalDate(from)) {
    bounds.occurred_from = localDayStart(from).toISOString()
  }
  if (to && isLocalDate(to)) {
    const nextDay = localDayStart(to)
    nextDay.setDate(nextDay.getDate() + 1)
    bounds.occurred_to = new Date(nextDay.getTime() - 1)
      .toISOString()
      .replace(/\.999Z$/, ".999999Z")
  }
  return bounds
}

export function auditFiltersFromSearch(search: AuditSearch): AuditLogFilters {
  const bounds = localDayBounds(search.from, search.to)
  const workspace = auditWorkspaceFromScope(search.scope)
  return {
    ...(search.actor_type ? { actor_type: search.actor_type } : {}),
    ...(search.actor_id ? { actor_id: search.actor_id } : {}),
    ...(search.resource_type ? { resource_type: search.resource_type } : {}),
    ...(workspace ? { workspace } : {}),
    ...(search.scope === "instance" ? { instance_only: true } : {}),
    ...(search.project && (!search.scope || workspace)
      ? { project: search.project }
      : {}),
    ...bounds,
    ...(search.request_id ? { request_id: search.request_id } : {}),
  }
}

type AuditRequestGroup = {
  key: string
  records: AuditLog[]
  requestCount: number
}

export function groupAuditRequests(records: AuditLog[]): AuditRequestGroup[] {
  const groups = new Map<string, AuditRequestGroup>()
  for (const record of records) {
    const key = record.request_id ?? record.id
    const group = groups.get(key)
    if (group) {
      group.records.push(record)
    } else {
      groups.set(key, {
        key,
        records: [record],
        requestCount: record.request_id ? record.request_count : 1,
      })
    }
  }
  return [...groups.values()]
}

export function mergeAuditPages(pages: AuditLogList[]): {
  items: AuditLog[]
  names: Record<string, string>
} {
  const names: Record<string, string> = {}
  for (const page of pages) Object.assign(names, page.names)
  return { items: pages.flatMap((page) => page.items), names }
}

type AuditDiffChange = { before: unknown; after: unknown }

function isAuditObject(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value)
}

function sameAuditValue(before: unknown, after: unknown): boolean {
  if (before === after) return true
  if (Array.isArray(before) && Array.isArray(after)) {
    return before.length === after.length &&
      before.every((value, index) => sameAuditValue(value, after[index]))
  }
  if (!isAuditObject(before) || !isAuditObject(after)) return false
  const beforeEntries = Object.entries(before)
  const afterEntries = Object.entries(after)
  return beforeEntries.length === afterEntries.length &&
    beforeEntries.every(([key, value]) =>
      Object.hasOwn(after, key) && sameAuditValue(value, after[key]),
    )
}

export function auditDiffChanges(record: AuditLog): [string, AuditDiffChange][] {
  const grant = record.resource_type === "role_grant"
    ? auditGrantDetails(record)
    : undefined
  return Object.entries(record.changes).flatMap(([field, value]) => {
    if (!value || typeof value !== "object" || Array.isArray(value)) return []
    if (!("before" in value) || !("after" in value)) return []
    if (record.resource_type === "role_grant" && (field === "resource" || field === "action")) {
      return []
    }
    if (
      field === "field_groups" &&
      record.resource_type === "role_grant" &&
      (grant?.resource !== "work_item" || grant.action !== "update")
    ) {
      return []
    }
    if (sameAuditValue(value.before, value.after)) return []
    return [[field, { before: value.before, after: value.after }]]
  })
}

// Only *_id fields are IDs; other user-typed text must not be swapped for a name.
export function resolveAuditNames(
  value: unknown,
  names: Record<string, string>,
  field?: string,
): unknown {
  if (typeof value === "string") {
    if (field !== undefined && !field.endsWith("_id")) return value
    // hasOwn: "constructor" or "__proto__" must not hit Object.prototype.
    if (Object.hasOwn(names, value)) return names[value]
    return UUID_PATTERN.test(value) ? shortAuditId(value) : value
  }
  if (Array.isArray(value)) {
    return value.map((item) => resolveAuditNames(item, names, field))
  }
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value).map(([key, item]) => [
        key,
        resolveAuditNames(item, names, key),
      ]),
    )
  }
  return value
}

export function displayAuditValue(
  value: unknown,
  names: Record<string, string>,
  emptyLabel: string,
  field?: string,
): string {
  const resolved = resolveAuditNames(value, names, field)
  if (resolved === null) return emptyLabel
  if (resolved === undefined) return ""
  if (typeof resolved === "string") return resolved
  if (typeof resolved === "number" || typeof resolved === "boolean") {
    return String(resolved)
  }
  return JSON.stringify(resolved, null, 2)
}

export function shortAuditId(value: string): string {
  return value.length > 16 ? `${value.slice(0, 8)}…${value.slice(-4)}` : value
}

function formatAuditDateParts(
  date: Date,
  language: string,
  includeYear = false,
): string {
  const options: Intl.DateTimeFormatOptions = { day: "2-digit", month: "2-digit" }
  if (includeYear) options.year = "numeric"
  return new Intl.DateTimeFormat(language, options)
    .formatToParts(date)
    .filter((part) => part.type !== "literal")
    .map((part) => part.value)
    .join("/")
}

export function formatAuditDate(value: string, language: string): string {
  const [year, month, day] = value.split("-").map(Number)
  return formatAuditDateParts(new Date(year, month - 1, day), language)
}

export function auditGrantDetails(
  record: AuditLog,
): { roleId: string; resource: string; action: string } | undefined {
  if (record.resource_type !== "role_grant" || !record.resource_id) return undefined
  const [roleId, resource, action, ...extra] = record.resource_id.split(":")
  if (!roleId || !resource || !action || extra.length > 0) return undefined
  return { roleId, resource, action }
}

export function auditTimeParts(
  value: string,
  language: string,
  now = new Date(),
): {
  relativeDay: "today" | "yesterday" | null
  date: string
  time: string
  title: string
} {
  const date = new Date(value)
  const dateStart = new Date(date.getFullYear(), date.getMonth(), date.getDate())
  const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const yesterdayStart = new Date(todayStart)
  yesterdayStart.setDate(yesterdayStart.getDate() - 1)
  let relativeDay: "today" | "yesterday" | null = null
  if (dateStart.getTime() === todayStart.getTime()) relativeDay = "today"
  else if (dateStart.getTime() === yesterdayStart.getTime()) relativeDay = "yesterday"
  return {
    relativeDay,
    date: formatAuditDateParts(date, language, date.getFullYear() !== now.getFullYear()),
    time: new Intl.DateTimeFormat(language, {
      hour: "2-digit",
      minute: "2-digit",
    }).format(date),
    title: new Intl.DateTimeFormat(language, {
      dateStyle: "full",
      timeStyle: "long",
    }).format(date),
  }
}

export function auditTargetName(
  record: AuditLog,
  names: Record<string, string>,
): string | undefined {
  const emailChange = record.resource_type === "user" && record.action === "login_failed"
    ? record.changes.email
    : undefined
  if (
    emailChange &&
    typeof emailChange === "object" &&
    "after" in emailChange &&
    typeof emailChange.after === "string"
  ) {
    return emailChange.after
  }
  if (
    (record.resource_type === "instance_settings" || record.resource_type === "smtp_settings") &&
    record.resource_id === "1"
  ) {
    return undefined
  }
  if (record.resource_type === "email_template" && record.resource_id) {
    return record.resource_id.replace(":", " ")
  }
  const resourceId = record.resource_type === "role_grant"
    ? auditGrantDetails(record)?.roleId ?? record.resource_id?.split(":", 1)[0]
    : record.resource_id
  if (!resourceId) return undefined
  return names[resourceId] ?? shortAuditId(resourceId)
}
