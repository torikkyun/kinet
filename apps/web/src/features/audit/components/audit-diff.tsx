import { useState } from "react"
import { useTranslation } from "react-i18next"
import { cn } from "cn"

import type { AuditLog } from "@/api/endpoints/audit"
import { Button } from "@/components/ui/button"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { formatDateTime } from "@/lib/format-date"

import { auditDiffChanges, displayAuditValue } from "../audit-utils"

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
    return formatDateTime(value, language, { seconds: true }) ?? value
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

export function AuditDiff({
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
