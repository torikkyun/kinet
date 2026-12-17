import { Fragment, useId, type ReactNode } from "react"
import {
  CheckIcon,
  ChevronDownIcon,
  MinusIcon,
  PencilIcon,
  PlusIcon,
} from "lucide-react"
import { useTranslation } from "react-i18next"

import type { PermissionCatalogEntry, RoleGrant } from "@/api/endpoints/roles"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible"
import {
  Field,
  FieldContent,
  FieldDescription,
  FieldLabel,
  FieldLegend,
  FieldSet,
} from "@/components/ui/field"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { Separator } from "@/components/ui/separator"

const ACTION_ORDER = ["read", "create", "update", "delete"]
const FIELD_GROUPS = [
  "content",
  "state",
  "schedule",
  "assignment",
  "classification",
  "structure",
] as const satisfies readonly RoleGrant["field_groups"][number][]

type FieldGroup = (typeof FIELD_GROUPS)[number]
type PermissionResource = PermissionCatalogEntry["resource"]

export type RoleGrantDraft = Omit<RoleGrant, "field_groups"> & {
  field_groups: RoleGrant["field_groups"] | null
}

export type GrantChangeKind = "add" | "remove" | "edit"

const RESOURCE_SECTIONS = [
  { key: "workspace", resources: ["workspace", "role"] },
  { key: "both", resources: ["member", "audit_log"] },
  {
    key: "project",
    resources: [
      "project",
      "work_item",
      "comment",
      "state",
      "label",
      "timeline",
      "dashboard",
    ],
  },
] as const satisfies readonly {
  key: string
  resources: readonly PermissionResource[]
}[]

const RESOURCE_NOTES: Partial<Record<PermissionResource, string>> = {
  role: "roles.resourceNotes.role",
  member: "roles.resourceNotes.member",
  comment: "roles.resourceNotes.comment",
}

type RoleGrantMatrixProps = {
  catalog: PermissionCatalogEntry[]
  grants: RoleGrantDraft[]
  editable?: boolean
  disabled?: boolean
  fieldGroupsError?: string
  changeKinds: ReadonlyMap<string, GrantChangeKind>
  onGrantChange?: (
    next: RoleGrantDraft | null,
    previous: RoleGrantDraft | undefined,
  ) => void
}

function isScope(value: string): value is RoleGrant["scope"] {
  return value === "all" || value === "own" || value === "assigned"
}

function ChangeMark({ kind }: { kind?: GrantChangeKind }) {
  const { t } = useTranslation()
  if (!kind) return null
  let Icon = PencilIcon
  if (kind === "add") Icon = PlusIcon
  if (kind === "remove") Icon = MinusIcon

  return (
    <Badge variant="outline" className="shrink-0 px-1">
      <Icon aria-hidden="true" />
      <span className="sr-only">
        {t(`roles.changeKinds.${kind}`)}, {t("roles.unsavedBadge")}
      </span>
    </Badge>
  )
}

function GrantCell({
  permission,
  grant,
  editable,
  disabled,
  showLabel,
  changeKind,
  onGrantChange,
}: {
  permission: PermissionCatalogEntry
  grant: RoleGrantDraft | undefined
  editable: boolean
  disabled: boolean
  showLabel?: boolean
  changeKind?: GrantChangeKind
  onGrantChange?: RoleGrantMatrixProps["onGrantChange"]
}) {
  const { t } = useTranslation()
  const resourceLabel = t(`roles.resources.${permission.resource}`, {
    defaultValue: permission.resource,
  })
  const actionLabel = t(`roles.actions.${permission.action}`, {
    defaultValue: permission.action,
  })
  const grantLabel = `${resourceLabel}: ${actionLabel}`
  let actionNote: string | undefined
  if (permission.resource === "member" && permission.action !== "read") {
    actionNote = t(`roles.memberActions.${permission.action}`)
  } else if (
    permission.resource === "project" &&
    permission.action === "delete"
  ) {
    actionNote = t("roles.archiveAction")
  }
  const hasWorkspaceScope =
    permission.resource === "project" && permission.action === "create"
  const canEdit = editable && onGrantChange !== undefined

  if (canEdit) {
    const defaultScope = permission.scopes.find(isScope) ?? "all"
    return (
      <div className="flex min-w-0 flex-wrap items-center gap-2">
        {showLabel && <span className="w-24 shrink-0">{actionLabel}</span>}
        <Checkbox
          checked={grant !== undefined}
          disabled={disabled}
          aria-label={grantLabel}
          onCheckedChange={(checked) =>
            onGrantChange(
              checked === true
                ? {
                    action: permission.action,
                    field_groups: [],
                    resource: permission.resource,
                    scope: defaultScope,
                  }
                : null,
              grant,
            )
          }
        />
        {actionNote && <span>{actionNote}</span>}
        {hasWorkspaceScope && (
          <Badge variant="outline">{t("roles.projectCreateScope")}</Badge>
        )}
        {grant && permission.scopes.length > 1 && (
          <Select
            items={permission.scopes.filter(isScope).map((scope) => ({
              label: t(`roles.scopes.${scope}`),
              value: scope,
            }))}
            value={grant.scope}
            disabled={disabled}
            onValueChange={(value) => {
              if (value && isScope(value))
                onGrantChange({ ...grant, scope: value }, grant)
            }}
          >
            <SelectTrigger
              aria-label={t("roles.scopeFor", { grant: grantLabel })}
              size="sm"
            >
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                {permission.scopes.filter(isScope).map((scope) => (
                  <SelectItem key={scope} value={scope}>
                    {t(`roles.scopes.${scope}`)}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        )}
        <ChangeMark kind={changeKind} />
      </div>
    )
  }

  if (!grant) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        {showLabel && <span className="w-24 shrink-0">{actionLabel}</span>}
        <Checkbox
          checked={false}
          disabled
          aria-label={t("roles.notGrantedFor", { grant: grantLabel })}
        />
        {actionNote && <span>{actionNote}</span>}
        {hasWorkspaceScope && (
          <Badge variant="outline">{t("roles.projectCreateScope")}</Badge>
        )}
        <ChangeMark kind={changeKind} />
      </div>
    )
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      {showLabel && <span className="w-24 shrink-0">{actionLabel}</span>}
      <CheckIcon aria-label={t("roles.grantedFor", { grant: grantLabel })} />
      {actionNote && <span>{actionNote}</span>}
      {hasWorkspaceScope && (
        <Badge variant="outline">{t("roles.projectCreateScope")}</Badge>
      )}
      {permission.scopes.length > 1 && (
        <Badge variant={grant.scope === "all" ? "outline" : "secondary"}>
          {t(`roles.scopes.${grant.scope}`)}
        </Badge>
      )}
      <ChangeMark kind={changeKind} />
    </div>
  )
}

function FieldGroups({
  grant,
  editable,
  disabled,
  error,
  onGrantChange,
}: {
  grant: RoleGrantDraft
  editable: boolean
  disabled: boolean
  error?: string
  onGrantChange?: RoleGrantMatrixProps["onGrantChange"]
}) {
  const { t } = useTranslation()
  const controlIdPrefix = useId()
  const allSelected = grant.field_groups?.length === 0

  function toggleFieldGroup(group: FieldGroup, checked: boolean) {
    if (!onGrantChange) return
    const selected = allSelected
      ? [...FIELD_GROUPS]
      : (grant.field_groups ?? [])
    const next = FIELD_GROUPS.filter((item) =>
      item === group ? checked : selected.includes(item),
    )
    onGrantChange(
      {
        ...grant,
        field_groups:
          next.length === 0
            ? null
            : next.length === FIELD_GROUPS.length
              ? []
              : next,
      },
      grant,
    )
  }

  return (
    <FieldSet className="gap-2">
      <FieldLegend variant="label">
        {allSelected
          ? t("roles.fieldGroupsAll")
          : t("roles.fieldGroupsPartial", {
              count: grant.field_groups?.length ?? 0,
            })}
      </FieldLegend>
      <div className="grid gap-x-6 gap-y-2 sm:grid-cols-2 lg:grid-cols-3">
        {FIELD_GROUPS.map((group) => {
          const checked =
            allSelected || grant.field_groups?.includes(group) === true
          const label = t(`roles.fieldGroups.${group}`)
          const id = `${controlIdPrefix}-${grant.resource}-${group}`
          let control: ReactNode
          if (editable && onGrantChange) {
            control = (
              <Checkbox
                id={id}
                checked={checked}
                disabled={disabled}
                aria-label={label}
                onCheckedChange={(value) =>
                  toggleFieldGroup(group, value === true)
                }
              />
            )
          } else if (checked) {
            control = <CheckIcon aria-label={t("roles.granted")} />
          } else {
            control = (
              <MinusIcon
                aria-label={t("roles.notGranted")}
                className="text-muted-foreground"
              />
            )
          }
          return (
            <Field key={group} orientation="horizontal">
              {control}
              <FieldContent className="min-w-0">
                <FieldLabel
                  htmlFor={editable && onGrantChange ? id : undefined}
                >
                  {label}
                </FieldLabel>
                <FieldDescription className="min-w-0 whitespace-normal break-words text-xs">
                  {t(`roles.fieldGroupFields.${group}`)}
                </FieldDescription>
              </FieldContent>
            </Field>
          )
        })}
      </div>
      {(grant.field_groups === null || error) && (
        <p className="text-sm text-destructive" role="alert">
          {error ?? t("roles.fieldGroupsRequired")}
        </p>
      )}
    </FieldSet>
  )
}

type ResourcePermissions = {
  resource: PermissionResource
  permissions: PermissionCatalogEntry[]
  updatePermission?: PermissionCatalogEntry
  updateGrant?: RoleGrantDraft
}

type PermissionSection = {
  key: string
  resources: ResourcePermissions[]
}

function MatrixTable({
  actionNames,
  sections,
  ...props
}: RoleGrantMatrixProps & {
  actionNames: string[]
  sections: PermissionSection[]
}) {
  const { t } = useTranslation()

  return (
    <Table className="min-w-[56rem] table-fixed">
      <TableHeader>
        <TableRow>
          <TableHead className="w-48 whitespace-normal">
            {t("roles.resource")}
          </TableHead>
          {actionNames.map((action) => (
            <TableHead key={action}>
              {t(`roles.actions.${action}`, { defaultValue: action })}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      {sections.map((section) => (
        <TableBody key={section.key}>
          <TableRow className="bg-muted/50 hover:bg-muted/50">
            <TableCell
              colSpan={actionNames.length + 1}
              className="whitespace-normal"
            >
              <span className="font-medium">
                {t(`roles.sections.${section.key}.title`)}
              </span>
              <span className="text-muted-foreground">
                {" "}
                · {t(`roles.sections.${section.key}.description`)}
              </span>
            </TableCell>
          </TableRow>
          {section.resources.map(
            ({ resource, permissions, updatePermission, updateGrant }) => (
              <Fragment key={resource}>
                <TableRow>
                  <TableHead scope="row" className="h-auto whitespace-normal">
                    {t(`roles.resources.${resource}`, {
                      defaultValue: resource,
                    })}
                    {RESOURCE_NOTES[resource] && (
                      <span className="mt-1 block text-xs font-normal text-muted-foreground">
                        {t(RESOURCE_NOTES[resource]!)}
                      </span>
                    )}
                  </TableHead>
                  {actionNames.map((action) => {
                    const permission = permissions.find(
                      (item) => item.action === action,
                    )
                    const grant = props.grants.find(
                      (item) =>
                        item.resource === resource && item.action === action,
                    )
                    return (
                      <TableCell key={action}>
                        {permission ? (
                          <GrantCell
                            permission={permission}
                            grant={grant}
                            editable={props.editable ?? false}
                            disabled={props.disabled ?? false}
                            changeKind={props.changeKinds.get(
                              `${resource}:${action}`,
                            )}
                            onGrantChange={props.onGrantChange}
                          />
                        ) : (
                          <>
                            <span
                              aria-hidden="true"
                              className="text-muted-foreground"
                            >
                              —
                            </span>
                            <span className="sr-only">
                              {t("roles.notApplicable")}
                            </span>
                          </>
                        )}
                      </TableCell>
                    )
                  })}
                </TableRow>
                {updatePermission && updateGrant && (
                  <TableRow className="hover:bg-transparent">
                    <TableCell />
                    <TableCell
                      colSpan={actionNames.length}
                      className="whitespace-normal"
                    >
                      <FieldGroups
                        grant={updateGrant}
                        editable={props.editable ?? false}
                        disabled={props.disabled ?? false}
                        error={props.fieldGroupsError}
                        onGrantChange={props.onGrantChange}
                      />
                    </TableCell>
                  </TableRow>
                )}
              </Fragment>
            ),
          )}
        </TableBody>
      ))}
    </Table>
  )
}

function MatrixList({
  sections,
  changeKinds,
  ...props
}: RoleGrantMatrixProps & { sections: PermissionSection[] }) {
  const { t } = useTranslation()

  return (
    <div className="flex min-w-0 flex-col gap-6">
      {sections.map((section) => (
        <section key={section.key} className="flex min-w-0 flex-col gap-2">
          <h3 className="font-medium">
            {t(`roles.sections.${section.key}.title`)}
          </h3>
          <p className="text-sm text-muted-foreground">
            {t(`roles.sections.${section.key}.description`)}
          </p>
          {section.resources.map(
            ({ resource, permissions, updatePermission, updateGrant }) => {
              const resourceGrants = props.grants.filter(
                (grant) => grant.resource === resource,
              )
              const summary = permissions.flatMap((permission) => {
                const grant = resourceGrants.find(
                  (item) => item.action === permission.action,
                )
                if (!grant) return []
                const action = t(`roles.actions.${permission.action}`, {
                  defaultValue: permission.action,
                })
                return [
                  permission.scopes.length > 1
                    ? `${action} (${t(`roles.scopes.${grant.scope}`)})`
                    : action,
                ]
              })
              const hasChanges = permissions.some((permission) =>
                changeKinds.has(`${resource}:${permission.action}`),
              )
              const noteKey = RESOURCE_NOTES[resource]

              return (
                <div key={resource} className="min-w-0 rounded-lg border">
                  <Collapsible>
                    <CollapsibleTrigger
                      render={
                        <Button
                          variant="ghost"
                          className="h-auto min-h-11 w-full min-w-0 justify-between gap-2 whitespace-normal text-left"
                        />
                      }
                    >
                      <span className="min-w-0 flex-1">
                        <span className="block font-medium">
                          {t(`roles.resources.${resource}`, {
                            defaultValue: resource,
                          })}
                        </span>
                        <span className="block text-xs font-normal text-muted-foreground">
                          {summary.length > 0
                            ? summary.join(", ")
                            : t("roles.noGrantedActions")}
                        </span>
                      </span>
                      <span className="flex shrink-0 items-center gap-2">
                        {hasChanges && (
                          <Badge variant="outline">
                            {t("roles.unsavedBadge")}
                          </Badge>
                        )}
                        <ChevronDownIcon aria-hidden="true" />
                      </span>
                    </CollapsibleTrigger>
                    <CollapsibleContent>
                      <Separator />
                      <div className="flex min-w-0 flex-col gap-3 p-3">
                        {noteKey && (
                          <p className="text-xs text-muted-foreground">
                            {t(noteKey)}
                          </p>
                        )}
                        {permissions.map((permission) => {
                          const grant = resourceGrants.find(
                            (item) => item.action === permission.action,
                          )
                          return (
                            <GrantCell
                              key={permission.action}
                              permission={permission}
                              grant={grant}
                              editable={props.editable ?? false}
                              disabled={props.disabled ?? false}
                              showLabel
                              changeKind={changeKinds.get(
                                `${resource}:${permission.action}`,
                              )}
                              onGrantChange={props.onGrantChange}
                            />
                          )
                        })}
                        {updatePermission && updateGrant && (
                          <FieldGroups
                            grant={updateGrant}
                            editable={props.editable ?? false}
                            disabled={props.disabled ?? false}
                            error={props.fieldGroupsError}
                            onGrantChange={props.onGrantChange}
                          />
                        )}
                      </div>
                    </CollapsibleContent>
                  </Collapsible>
                </div>
              )
            },
          )}
        </section>
      ))}
    </div>
  )
}

export function RoleGrantMatrix({
  catalog,
  grants,
  editable = false,
  disabled = false,
  fieldGroupsError,
  changeKinds,
  onGrantChange,
}: RoleGrantMatrixProps) {
  const { t } = useTranslation()
  const actionNames = [
    ...new Set(catalog.map((permission) => permission.action)),
  ].sort((left, right) => {
    const leftOrder = ACTION_ORDER.indexOf(left)
    const rightOrder = ACTION_ORDER.indexOf(right)
    if (leftOrder === -1)
      return rightOrder === -1 ? left.localeCompare(right) : 1
    if (rightOrder === -1) return -1
    return leftOrder - rightOrder
  })
  const permissionsByResource = catalog.reduce((groups, permission) => {
    const group = groups.get(permission.resource) ?? []
    group.push(permission)
    groups.set(permission.resource, group)
    return groups
  }, new Map<PermissionResource, PermissionCatalogEntry[]>())
  const sections = RESOURCE_SECTIONS.flatMap((section) => {
    const resources = section.resources.flatMap((resource) => {
      const permissions = permissionsByResource.get(resource)
      if (!permissions) return []
      const updatePermission = permissions.find(
        (permission) =>
          permission.action === "update" && permission.has_field_groups,
      )
      const updateGrant = grants.find(
        (grant) => grant.resource === resource && grant.action === "update",
      )
      return [{ resource, permissions, updatePermission, updateGrant }]
    })
    return resources.length > 0 ? [{ key: section.key, resources }] : []
  })
  const matrixProps = {
    catalog,
    grants,
    editable,
    disabled,
    fieldGroupsError,
    changeKinds,
    onGrantChange,
  }

  return (
    <div className="min-w-0">
      <p className="mb-3 text-xs text-muted-foreground">
        {t("roles.matrixLegend")}
      </p>
      <div className="hidden min-w-0 lg:block">
        <MatrixTable
          {...matrixProps}
          actionNames={actionNames}
          sections={sections}
        />
      </div>
      <div className="min-w-0 lg:hidden">
        <MatrixList {...matrixProps} sections={sections} />
      </div>
    </div>
  )
}
