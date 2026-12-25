import { useRef, type ReactNode } from "react"
import { useTranslation } from "react-i18next"

import type { AuditActor } from "@/api/endpoints/audit"
import { Button } from "@/components/ui/button"
import { Field, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"

import { AUDIT_RESOURCE_TYPES, shortAuditId, type AuditSearch } from "../audit-utils"
import { AuditDateFilter } from "./audit-date-filter"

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

export function AuditFilters({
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
    `${project.key} ${project.name}${project.archived ? ` (${t("audit.archivedProject")})` : ""}`
  // Nút xóa unmount ô mã yêu cầu cùng lúc với việc xóa; ô mới phải nhận focus.
  const focusRequestOnMount = useRef(false)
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
              {actorSelected
                ? actorOptionName(actorSelected, t)
                : search.actor_id
                  ? shortAuditId(search.actor_id)
                  : search.actor_type
                    ? t(`audit.actorTypes.${search.actor_type}`)
                    : t("audit.allActors")}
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
            disabled={projectsLoading || (projects.length === 0 && !search.project)}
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
          ref={(element) => {
            // Ref chạy ở mỗi lần render; chỉ nhận focus ở lần render đã xóa mã, không phải lần còn mã cũ.
            if (element && !search.request_id && focusRequestOnMount.current) {
              focusRequestOnMount.current = false
              element.focus()
            }
          }}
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
        {search.request_id && (
          <Button
            variant="ghost"
            size="xs"
            className="justify-self-start"
            onClick={() => {
              focusRequestOnMount.current = true
              updateSearch({ request_id: undefined })
            }}
          >
            {t("audit.clearRequestId")}
          </Button>
        )}
      </Field>
    </div>
  )
}
