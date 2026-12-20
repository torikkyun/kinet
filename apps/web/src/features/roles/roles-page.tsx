import { useRef, useState } from "react"
import { useBlocker } from "@tanstack/react-router"
import {
  ChevronDownIcon,
  CopyIcon,
  PencilIcon,
  PlusIcon,
  ShieldAlertIcon,
  ShieldCheckIcon,
  ShieldIcon,
  Trash2Icon,
  TriangleAlertIcon,
} from "lucide-react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
import { getApiFieldErrors } from "@/api/field-errors"
import type {
  PermissionCatalogEntry,
  RoleGrantInput,
  WorkspaceRole,
} from "@/api/endpoints/roles"
import { ErrorAlert } from "@/components/error-alert"
import { NotFound } from "@/components/not-found"
import { PageHeader } from "@/components/page-header"
import {
  Alert,
  AlertAction,
  AlertDescription,
  AlertTitle,
} from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardTitle,
} from "@/components/ui/card"
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible"
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import { useCurrentWorkspace } from "@/hooks/use-current-workspace"
import type { Workspace } from "@/api/endpoints/workspaces"

import { DeleteRoleDialog } from "./components/delete-role-dialog"
import { DiscardChangesDialog } from "./components/discard-changes-dialog"
import { RoleGrantMatrix } from "./components/role-grant-matrix"
import type {
  GrantChangeKind,
  RoleGrantDraft,
} from "./components/role-grant-matrix"
import { RoleFormDialog } from "./components/role-form-dialog"
import type {
  RoleFormMode,
  RoleFormValues,
} from "./components/role-form-dialog"
import { RoleList } from "./components/role-list"
import {
  useCloneRole,
  useCreateRole,
  useDeleteRole,
  usePermissionCatalog,
  useReplaceRoleGrants,
  useRoles,
  useUpdateRole,
} from "./hooks/use-roles"

type RoleDialogMode = RoleFormMode | "delete"
type DiscardIntent =
  | { type: "select-role"; roleId: string }
  | { type: "open-dialog"; dialog: RoleDialogMode }

function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404
}

function isGrantScope(scope: string): scope is RoleGrantDraft["scope"] {
  return scope === "all" || scope === "own" || scope === "assigned"
}

function isMemberAdminGrant(grants: RoleGrantDraft[]): boolean {
  return grants.some(
    (grant) =>
      grant.resource === "member" &&
      (grant.action === "create" ||
        grant.action === "update" ||
        grant.action === "delete"),
  )
}

function grantSnapshot(grants: RoleGrantDraft[]): string {
  return JSON.stringify(
    grants
      .map((grant) => ({
        ...grant,
        field_groups:
          grant.field_groups === null ? null : [...grant.field_groups].sort(),
      }))
      .sort(
        (left, right) =>
          left.resource.localeCompare(right.resource) ||
          left.action.localeCompare(right.action),
      ),
  )
}

type GrantChange = {
  key: string
  kind: GrantChangeKind
  before?: RoleGrantDraft
  after?: RoleGrantDraft
}

function getGrantChanges(
  before: RoleGrantDraft[],
  after: RoleGrantDraft[],
): GrantChange[] {
  const beforeByKey = new Map(
    before.map((grant) => [`${grant.resource}:${grant.action}`, grant]),
  )
  const afterByKey = new Map(
    after.map((grant) => [`${grant.resource}:${grant.action}`, grant]),
  )
  const keys = new Set([...beforeByKey.keys(), ...afterByKey.keys()])
  const changes: GrantChange[] = []
  for (const key of keys) {
    const oldGrant = beforeByKey.get(key)
    const newGrant = afterByKey.get(key)
    if (oldGrant === undefined && newGrant !== undefined) {
      changes.push({ key, kind: "add", after: newGrant })
    } else if (oldGrant !== undefined && newGrant === undefined) {
      changes.push({ key, kind: "remove", before: oldGrant })
    } else if (
      oldGrant !== undefined &&
      newGrant !== undefined &&
      grantSnapshot([oldGrant]) !== grantSnapshot([newGrant])
    ) {
      changes.push({ key, kind: "edit", before: oldGrant, after: newGrant })
    }
  }
  return changes
}

function grantDetails(
  grant: RoleGrantDraft,
  permission: PermissionCatalogEntry | undefined,
  t: ReturnType<typeof useTranslation>["t"],
): string {
  const details: string[] = []
  if (permission && permission.scopes.length > 1) {
    details.push(t(`roles.scopes.${grant.scope}`))
  }
  if (permission?.has_field_groups) {
    if (grant.field_groups === null) {
      details.push(t("roles.noFieldGroups"))
    } else if (grant.field_groups.length === 0) {
      details.push(t("roles.allFieldGroups"))
    } else {
      details.push(
        grant.field_groups
          .map((group) => t(`roles.fieldGroups.${group}`))
          .join(", "),
      )
    }
  }
  return details.join(", ")
}

function GrantChangeList({
  changes,
  catalog,
}: {
  changes: GrantChange[]
  catalog: PermissionCatalogEntry[]
}) {
  const { t } = useTranslation()

  return (
    <ul
      className="grid max-h-48 gap-2 overflow-y-auto sm:grid-cols-2"
      aria-label={t("roles.changeList")}
    >
      {changes.map((change) => {
        const [resource, action] = change.key.split(":")
        const resourceLabel = t(`roles.resources.${resource}`, {
          defaultValue: resource,
        })
        const actionLabel = t(`roles.actions.${action}`, {
          defaultValue: action,
        })
        const permission = catalog.find(
          (item) => item.resource === resource && item.action === action,
        )
        const before = change.before
          ? grantDetails(change.before, permission, t)
          : ""
        const after = change.after
          ? grantDetails(change.after, permission, t)
          : ""

        return (
          <li key={change.key} className="flex min-w-0 items-start gap-2">
            <Badge variant="outline">
              {t(`roles.changeKinds.${change.kind}`)}
            </Badge>
            <span className="min-w-0">
              <span className="font-medium">
                {resourceLabel}: {actionLabel}
              </span>
              {change.kind === "edit" ? (
                <span className="block text-muted-foreground">
                  {t("roles.changeFromTo", { before, after })}
                </span>
              ) : (
                (after || before) && (
                  <span className="block text-muted-foreground">
                    {after || before}
                  </span>
                )
              )}
            </span>
          </li>
        )
      })}
    </ul>
  )
}

function RolesContent({
  workspaceSlug,
  workspace,
  roles,
  catalog,
}: {
  workspaceSlug: string
  workspace: Workspace
  roles: WorkspaceRole[]
  catalog: PermissionCatalogEntry[]
}) {
  const { t } = useTranslation()
  const [selectedRoleId, setSelectedRoleId] = useState<string>()
  const [draftState, setDraftState] = useState<{
    roleId: string
    grants: RoleGrantDraft[]
  } | null>(null)
  const [dialog, setDialog] = useState<RoleDialogMode | null>(null)
  const [discardIntent, setDiscardIntent] = useState<DiscardIntent | null>(null)
  const [pageError, setPageError] = useState<unknown>(null)
  const deleteInFlight = useRef(false)
  const saveInFlight = useRef(false)
  const createMutation = useCreateRole(workspaceSlug)
  const updateMutation = useUpdateRole(workspaceSlug)
  const cloneMutation = useCloneRole(workspaceSlug)
  const deleteMutation = useDeleteRole(workspaceSlug)
  const grantsMutation = useReplaceRoleGrants(workspaceSlug)
  const selectedRole =
    roles.find((role) => role.id === selectedRoleId) ?? roles[0]
  const canEdit =
    selectedRole !== undefined &&
    workspace.can.manage_roles &&
    selectedRole.can.update
  let assignmentLabel = t("roles.notAssigned")
  if (selectedRole?.workspace_member_count) {
    assignmentLabel = t("roles.assignedCount", {
      count: selectedRole.workspace_member_count,
    })
  } else if (selectedRole?.override_count) {
    assignmentLabel = t("roles.notAssignedInWorkspace")
  }
  const draftGrants =
    selectedRole && draftState?.roleId === selectedRole.id
      ? draftState.grants
      : null
  const changes =
    selectedRole && draftGrants
      ? getGrantChanges(selectedRole.grants as RoleGrantDraft[], draftGrants)
      : []
  const isDirty = changes.length > 0
  const changeKinds = new Map(
    changes.map(({ key, kind }) => [key, kind] as const),
  )
  const roleAssignmentCount = selectedRole
    ? selectedRole.workspace_member_count + selectedRole.override_count
    : 0
  const activeGrants =
    draftGrants ?? (selectedRole?.grants as RoleGrantDraft[] | undefined) ?? []
  let draftIsMemberAdmin = selectedRole?.is_member_admin ?? false
  if (draftGrants) draftIsMemberAdmin = isMemberAdminGrant(draftGrants)
  const willBecomeMemberAdmin =
    canEdit &&
    isDirty &&
    selectedRole?.is_member_admin === false &&
    draftIsMemberAdmin
  const willStopBeingMemberAdmin =
    canEdit &&
    isDirty &&
    selectedRole?.is_member_admin === true &&
    !draftIsMemberAdmin
  const commentHasNoEffect =
    activeGrants.some((grant) => grant.resource === "comment") &&
    !activeGrants.some(
      (grant) => grant.resource === "work_item" && grant.action === "read",
    )
  const workItemReadPermission = catalog.find(
    (permission) =>
      permission.resource === "work_item" && permission.action === "read",
  )
  const blocker = useBlocker({
    shouldBlockFn: ({ current, next }) =>
      isDirty && current.pathname !== next.pathname,
    enableBeforeUnload: isDirty,
    withResolver: true,
  })
  const isBlockingNavigation = blocker.status === "blocked"
  const showDiscardDialog = isBlockingNavigation || discardIntent !== null
  const selectedRolePaths = getApiFieldErrors(grantsMutation.error)
  const fieldGroupsError = [...selectedRolePaths].some(
    (path) => path.startsWith("grants.") && path.includes("field_groups"),
  )
    ? t("roles.fieldGroupsValidation")
    : undefined

  function openRoleDialog(nextDialog: RoleDialogMode) {
    if (isDirty) {
      setDiscardIntent({ type: "open-dialog", dialog: nextDialog })
      return
    }
    setPageError(null)
    if (nextDialog === "create") createMutation.reset()
    if (nextDialog === "rename") updateMutation.reset()
    if (nextDialog === "clone") cloneMutation.reset()
    if (nextDialog === "delete") deleteMutation.reset()
    setDialog(nextDialog)
  }

  function selectRole(roleId: string) {
    if (!selectedRole || roleId === selectedRole.id) return
    if (isDirty) {
      setDiscardIntent({ type: "select-role", roleId })
      return
    }
    setSelectedRoleId(roleId)
    setDraftState(null)
    setPageError(null)
    grantsMutation.reset()
  }

  function cancelDiscard() {
    setDiscardIntent(null)
    if (blocker.status === "blocked") blocker.reset?.()
  }

  function discardAndContinue() {
    const intent = discardIntent
    setDraftState(null)
    grantsMutation.reset()
    setDiscardIntent(null)
    if (intent?.type === "select-role") {
      setSelectedRoleId(intent.roleId)
    } else if (intent?.type === "open-dialog") {
      setPageError(null)
      if (intent.dialog === "create") createMutation.reset()
      if (intent.dialog === "rename") updateMutation.reset()
      if (intent.dialog === "clone") cloneMutation.reset()
      if (intent.dialog === "delete") deleteMutation.reset()
      setDialog(intent.dialog)
    } else {
      blocker.proceed?.()
    }
  }

  function changeGrant(
    next: RoleGrantDraft | null,
    previous: RoleGrantDraft | undefined,
  ) {
    if (!selectedRole) return
    grantsMutation.reset()
    setPageError(null)
    setDraftState((current) => {
      const currentGrants =
        current?.roleId === selectedRole.id
          ? current.grants
          : (selectedRole.grants as RoleGrantDraft[])
      const changed = next ?? previous
      if (!changed) return current
      const key = `${changed.resource}:${changed.action}`
      const index = currentGrants.findIndex(
        (grant) => `${grant.resource}:${grant.action}` === key,
      )
      const updated = [...currentGrants]
      if (next && index >= 0) updated[index] = next
      else if (next) updated.push(next)
      else if (index >= 0) updated.splice(index, 1)
      return { roleId: selectedRole.id, grants: updated }
    })
  }

  function handleNotFound(error: unknown) {
    if (!isNotFound(error)) return false
    setPageError(error)
    setSelectedRoleId(undefined)
    setDraftState(null)
    grantsMutation.reset()
    setDialog(null)
    return true
  }

  async function submitRoleForm(values: RoleFormValues) {
    setPageError(null)
    try {
      if (dialog === "create") {
        const created = await createMutation.mutateAsync(values)
        setSelectedRoleId(created.id)
        toast.success(t("roles.toast.created", { name: values.name }))
      } else if (dialog === "rename" && selectedRole) {
        await updateMutation.mutateAsync({
          roleId: selectedRole.id,
          input: values,
        })
        toast.success(t("roles.toast.renamed", { name: values.name }))
      } else if (dialog === "clone" && selectedRole) {
        const created = await cloneMutation.mutateAsync({
          roleId: selectedRole.id,
          input: { name: values.name },
        })
        setSelectedRoleId(created.id)
        toast.success(t("roles.toast.cloned", { name: values.name }))
      }
      setDraftState(null)
      setDialog(null)
    } catch (error) {
      handleNotFound(error)
    }
  }

  async function confirmDelete() {
    if (!selectedRole || deleteInFlight.current) return
    deleteInFlight.current = true
    setPageError(null)
    try {
      await deleteMutation.mutateAsync(selectedRole.id)
      toast.success(t("roles.toast.deleted", { name: selectedRole.name }))
      setSelectedRoleId(undefined)
      setDraftState(null)
      setDialog(null)
    } catch (error) {
      handleNotFound(error)
    } finally {
      deleteInFlight.current = false
    }
  }

  async function saveGrants() {
    if (
      !selectedRole ||
      !draftGrants ||
      !isDirty ||
      draftGrants.some((grant) => grant.field_groups === null) ||
      saveInFlight.current
    ) {
      return
    }
    saveInFlight.current = true
    const grants: RoleGrantInput[] = draftGrants.map((grant) => ({
      ...grant,
      field_groups: grant.field_groups ?? [],
    }))
    setPageError(null)
    try {
      await grantsMutation.mutateAsync({ roleId: selectedRole.id, grants })
      toast.success(t("roles.toast.saved", { name: selectedRole.name }))
      setDraftState(null)
    } catch (error) {
      handleNotFound(error)
    } finally {
      saveInFlight.current = false
    }
  }

  const formMutation =
    dialog === "create"
      ? createMutation
      : dialog === "rename"
        ? updateMutation
        : cloneMutation

  return (
    <>
      <div className="flex min-w-0 flex-col gap-6">
        <PageHeader
          title={t("roles.title")}
          description={t(
            workspace.can.manage_roles
              ? "roles.descriptionManage"
              : "roles.description",
            { workspace: workspace.name },
          )}
        >
          {workspace.can.manage_roles ? (
            <Button onClick={() => openRoleDialog("create")}>
              <PlusIcon data-icon="inline-start" />
              {t("roles.create")}
            </Button>
          ) : (
            <Badge variant="outline">{t("roles.readOnly")}</Badge>
          )}
        </PageHeader>
        {pageError !== null && <ErrorAlert error={pageError} />}
        {roles.length === 0 ? (
          <Empty>
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <ShieldCheckIcon />
              </EmptyMedia>
              <EmptyTitle>{t("roles.emptyTitle")}</EmptyTitle>
              <EmptyDescription>
                {workspace.can.manage_roles
                  ? t("roles.emptyManageDescription")
                  : t("roles.emptyDescription")}
              </EmptyDescription>
            </EmptyHeader>
          </Empty>
        ) : (
          <div className="grid min-w-0 grid-cols-[minmax(0,1fr)] items-start gap-6 lg:grid-cols-[13rem_minmax(0,1fr)]">
            {selectedRole && (
              <>
                <RoleList
                  roles={roles}
                  selectedRole={selectedRole}
                  onSelect={selectRole}
                />
                <div className="min-w-0">
                  <div className="mb-6">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="grid min-w-0 gap-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <CardTitle className="break-words">
                            {selectedRole.name}
                          </CardTitle>
                          {selectedRole.is_member_admin && (
                            <Badge variant="secondary">
                              <ShieldCheckIcon data-icon="inline-start" />
                              {t("roles.memberAdmin")}
                            </Badge>
                          )}
                          <Badge variant="outline">{assignmentLabel}</Badge>
                        </div>
                        <CardDescription className="break-words">
                          {selectedRole.description || t("roles.noDescription")}
                        </CardDescription>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {selectedRole.can.update && (
                          <Button
                            variant="outline"
                            onClick={() => openRoleDialog("rename")}
                          >
                            <PencilIcon data-icon="inline-start" />
                            {t("roles.rename")}
                          </Button>
                        )}
                        {selectedRole.can.clone && (
                          <Button
                            variant="outline"
                            onClick={() => openRoleDialog("clone")}
                          >
                            <CopyIcon data-icon="inline-start" />
                            {t("roles.clone")}
                          </Button>
                        )}
                        {selectedRole.can.delete && (
                          <Button
                            variant="destructive"
                            onClick={() => openRoleDialog("delete")}
                          >
                            <Trash2Icon data-icon="inline-start" />
                            {t("roles.delete")}
                          </Button>
                        )}
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-2 text-sm text-muted-foreground">
                      <span>
                        {t("roles.overrideCount", {
                          count: selectedRole.override_count,
                        })}
                      </span>
                    </div>
                  </div>
                  <div className="min-w-0">
                    {willBecomeMemberAdmin && (
                      <Alert className="mb-4">
                        <ShieldAlertIcon />
                        <AlertTitle>
                          {t("roles.memberAdminWarning.title")}
                        </AlertTitle>
                        <AlertDescription>
                          {t("roles.memberAdminWarning.description")}
                        </AlertDescription>
                      </Alert>
                    )}
                    {willStopBeingMemberAdmin && (
                      <Alert className="mb-4">
                        <ShieldIcon />
                        <AlertTitle>
                          {t("roles.memberAdminRemovedWarning.title")}
                        </AlertTitle>
                        <AlertDescription>
                          {t("roles.memberAdminRemovedWarning.description")}
                        </AlertDescription>
                      </Alert>
                    )}
                    {commentHasNoEffect && (
                      <Alert className="mb-4 has-data-[slot=alert-action]:pr-2.5 sm:has-data-[slot=alert-action]:pr-18">
                        <TriangleAlertIcon />
                        <AlertTitle>
                          {t("roles.commentPermissionWarning.title")}
                        </AlertTitle>
                        <AlertDescription>
                          {t("roles.commentPermissionWarning.description")}
                        </AlertDescription>
                        {canEdit && workItemReadPermission && (
                          <AlertAction className="static col-start-2 mt-1 justify-self-start sm:absolute sm:top-2 sm:right-2">
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() =>
                                changeGrant(
                                  {
                                    action: "read",
                                    field_groups: [],
                                    resource: "work_item",
                                    scope:
                                      workItemReadPermission.scopes.find(
                                        isGrantScope,
                                      ) ?? "all",
                                  },
                                  undefined,
                                )
                              }
                            >
                              {t("roles.grantWorkItemRead")}
                            </Button>
                          </AlertAction>
                        )}
                      </Alert>
                    )}
                    {grantsMutation.error !== null && (
                      <div className="mb-4">
                        <ErrorAlert error={grantsMutation.error} />
                      </div>
                    )}
                    <RoleGrantMatrix
                      catalog={catalog}
                      grants={draftGrants ?? selectedRole.grants}
                      editable={canEdit}
                      disabled={grantsMutation.isPending}
                      fieldGroupsError={fieldGroupsError}
                      changeKinds={changeKinds}
                      onGrantChange={canEdit ? changeGrant : undefined}
                    />
                    {canEdit && isDirty && draftGrants && (
                      <Card
                        className="sticky bottom-4 z-10 mt-4"
                        role="region"
                        aria-label={t("roles.unsavedRegion")}
                      >
                        <Collapsible>
                          <CardContent className="grid gap-3">
                            <CollapsibleContent>
                              <div className="pb-3">
                                <GrantChangeList
                                  changes={changes}
                                  catalog={catalog}
                                />
                              </div>
                            </CollapsibleContent>
                            <div className="flex flex-wrap items-center justify-between gap-3">
                              <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
                                <span className="text-sm" role="status">
                                  {t("roles.unsavedCount", {
                                    count: changes.length,
                                  })}
                                </span>
                                <CollapsibleTrigger
                                  render={
                                    <Button variant="outline" size="sm" />
                                  }
                                >
                                  {t("roles.viewChanges")}
                                  <ChevronDownIcon data-icon="inline-end" />
                                </CollapsibleTrigger>
                                {roleAssignmentCount > 0 && (
                                  <span className="text-sm text-muted-foreground">
                                    {t("roles.applyImmediately", {
                                      count: roleAssignmentCount,
                                    })}
                                  </span>
                                )}
                              </div>
                              <div className="flex gap-2">
                                <Button
                                  variant="outline"
                                  disabled={grantsMutation.isPending}
                                  onClick={() => {
                                    setDraftState(null)
                                    grantsMutation.reset()
                                  }}
                                >
                                  {t("roles.cancelChanges")}
                                </Button>
                                <Button
                                  disabled={
                                    grantsMutation.isPending ||
                                    draftGrants.some(
                                      (grant) => grant.field_groups === null,
                                    )
                                  }
                                  onClick={() => void saveGrants()}
                                >
                                  {t("roles.save")}
                                </Button>
                              </div>
                            </div>
                          </CardContent>
                        </Collapsible>
                      </Card>
                    )}
                  </div>
                </div>
              </>
            )}
          </div>
        )}
      </div>
      {dialog && dialog !== "delete" && (
        <RoleFormDialog
          key={dialog}
          mode={dialog}
          role={selectedRole}
          pending={formMutation.isPending}
          error={formMutation.error}
          onClose={() => {
            formMutation.reset()
            setDialog(null)
          }}
          onErrorReset={formMutation.reset}
          onSubmit={submitRoleForm}
        />
      )}
      {dialog === "delete" && selectedRole && (
        <DeleteRoleDialog
          role={selectedRole}
          workspaceSlug={workspaceSlug}
          error={deleteMutation.error}
          pending={deleteMutation.isPending}
          onClose={() => {
            deleteMutation.reset()
            setDialog(null)
          }}
          onConfirm={() => void confirmDelete()}
        />
      )}
      <DiscardChangesDialog
        open={showDiscardDialog}
        onStay={cancelDiscard}
        onDiscard={discardAndContinue}
      />
    </>
  )
}

export function RolesPage({ workspaceSlug }: { workspaceSlug: string }) {
  const { t } = useTranslation()
  const { workspace, workspaces } = useCurrentWorkspace()
  const canReadRoles =
    workspace?.slug === workspaceSlug && workspace.can.read_roles
  const rolesQuery = useRoles(workspaceSlug, canReadRoles)
  const catalogQuery = usePermissionCatalog(canReadRoles)

  if (!workspace) {
    if (workspaces.isLoading) return <Skeleton className="h-64 w-full" />
    if (workspaces.isError) {
      return (
        <div className="flex flex-col items-start gap-3">
          <ErrorAlert error={workspaces.error} />
          <Button variant="outline" onClick={() => void workspaces.refetch()}>
            {t("common.retry")}
          </Button>
        </div>
      )
    }
    return <NotFound />
  }
  if (workspace.slug !== workspaceSlug || !workspace.can.read_roles)
    return <NotFound />

  const queryError = rolesQuery.error ?? catalogQuery.error
  if (queryError) {
    if (isNotFound(queryError)) return <NotFound />
    return (
      <div className="flex flex-col items-start gap-3">
        <ErrorAlert error={queryError} />
        <Button
          variant="outline"
          onClick={() => {
            void rolesQuery.refetch()
            void catalogQuery.refetch()
          }}
        >
          {t("common.retry")}
        </Button>
      </div>
    )
  }
  if (!rolesQuery.data || !catalogQuery.data)
    return <Skeleton className="h-64 w-full" />

  return (
    <RolesContent
      key={workspaceSlug}
      workspaceSlug={workspaceSlug}
      workspace={workspace}
      roles={rolesQuery.data}
      catalog={catalogQuery.data}
    />
  )
}
