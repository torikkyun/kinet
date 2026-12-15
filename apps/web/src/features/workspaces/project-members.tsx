import { useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
import type { AssignableRole, Project, ProjectMember } from "@/api/endpoints/projects"
import { getApiFieldErrors } from "@/api/field-errors"
import { ErrorAlert } from "@/components/error-alert"
import { NotFound } from "@/components/not-found"
import { RoleSelect } from "@/components/role-select"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty"
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Separator } from "@/components/ui/separator"
import { Skeleton } from "@/components/ui/skeleton"
import {
  useAssignableRoles,
  useProjectMembers,
  useRemoveProjectOverride,
  useUpdateProjectMember,
} from "@/hooks/use-projects"

function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404
}

const statusVariants: Record<ProjectMember["status"], "secondary" | "outline" | "destructive"> = {
  active: "secondary",
  invited: "outline",
  disabled: "destructive",
}

function OverrideDialog({
  member,
  project,
  roles,
  isLoading,
  error,
  onRetry,
  onRoleChange,
  onSave,
  isPending,
  mutationError,
  onClose,
}: {
  member: ProjectMember
  project: Project
  roles: AssignableRole[]
  isLoading: boolean
  error: unknown
  onRetry: () => void
  onRoleChange: (value: string | null) => void
  onSave: (roleId: string) => Promise<void>
  isPending: boolean
  mutationError: unknown
  onClose: () => void
}) {
  const { t } = useTranslation()
  const [roleId, setRoleId] = useState<string | null>(null)
  const fieldErrors = getApiFieldErrors(mutationError)
  const roleInvalid = fieldErrors.has("role_id")
  const options = roles.filter((role) => !member.is_override || role.id !== member.role_id)
  const selectedRole = options.find((role) => role.id === roleId)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (selectedRole) await onSave(selectedRole.id)
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form onSubmit={submit} className="contents">
          <DialogHeader>
            <DialogTitle>
              {t(member.is_override ? "projectSettings.changeOverride" : "projectSettings.setOverride")}
            </DialogTitle>
            <DialogDescription>
              {t("projectSettings.overrideDescription", { project: project.name })}
            </DialogDescription>
          </DialogHeader>
          <FieldGroup>
            <Field data-invalid={roleInvalid || undefined}>
              <FieldLabel htmlFor="project-member-role">
                {t("projectSettings.roleFor", { name: member.name || member.email })}
              </FieldLabel>
              <RoleSelect
                id="project-member-role"
                roles={options}
                value={roleId}
                onValueChange={(value) => {
                  setRoleId(value)
                  onRoleChange(value)
                }}
                placeholder={t("projectSettings.chooseRole")}
                disabled={isLoading || options.length === 0 || isPending}
                ariaInvalid={roleInvalid}
              />
              <FieldDescription role="status">
                {t("projectSettings.currentRole", {
                  role: member.role_name,
                  source: t(
                    member.is_override
                      ? "projectSettings.projectOverride"
                      : "projectSettings.workspaceRole",
                  ),
                })}
                {selectedRole &&
                  ` ${t("projectSettings.afterOverride", { role: selectedRole.name })}`}
                {!isLoading && !error && options.length === 0 && (
                  <> {t("projectSettings.noAssignableRoles")}</>
                )}
              </FieldDescription>
              {roleInvalid && <FieldError>{t("errors.VALIDATION_FAILED")}</FieldError>}
            </Field>
            {isLoading && <Skeleton className="h-10 w-full" />}
            {Boolean(error) && (
              <div className="flex flex-col gap-2">
                <ErrorAlert error={error} />
                <Button type="button" variant="outline" onClick={onRetry}>
                  {t("common.retry")}
                </Button>
              </div>
            )}
            {Boolean(mutationError) && !roleInvalid && (
              <ErrorAlert error={mutationError} />
            )}
          </FieldGroup>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose} disabled={isPending}>
              {t("projects.cancel")}
            </Button>
            <Button
              type="submit"
              disabled={!selectedRole || isLoading || !!error || isPending}
            >
              {isPending ? t("projectSettings.saving") : t("projectSettings.saveOverride")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function RemoveOverrideDialog({
  member,
  project,
  isPending,
  error,
  onRemove,
  onClose,
}: {
  member: ProjectMember
  project: Project
  isPending: boolean
  error: unknown
  onRemove: () => Promise<void>
  onClose: () => void
}) {
  const { t } = useTranslation()

  return (
    <Dialog open onOpenChange={(open) => !open && !isPending && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {t("projectSettings.removeOverrideTitle", {
              name: member.name || member.email,
              project: project.key,
            })}
          </DialogTitle>
          <DialogDescription>
            {t("projectSettings.removeOverrideDescription", { role: member.role_name })}
          </DialogDescription>
        </DialogHeader>
        {Boolean(error) && <ErrorAlert error={error} />}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose} disabled={isPending}>
            {t("projects.cancel")}
          </Button>
          <Button
            type="button"
            variant="destructive"
            onClick={() => void onRemove()}
            disabled={isPending}
          >
            {isPending ? t("projectSettings.removing") : t("projectSettings.removeOverride")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export function ProjectMembers({
  workspaceSlug,
  project,
}: {
  workspaceSlug: string
  project: Project
}) {
  const { t } = useTranslation()
  const members = useProjectMembers(workspaceSlug, project.key)
  const roles = useAssignableRoles(workspaceSlug, project.key, project.can.update_members)
  const updateMember = useUpdateProjectMember(workspaceSlug, project.key)
  const removeOverride = useRemoveProjectOverride(workspaceSlug, project.key)
  const [editing, setEditing] = useState<ProjectMember | null>(null)
  const [removing, setRemoving] = useState<ProjectMember | null>(null)
  const busy = updateMember.isPending || removeOverride.isPending

  function closeEditor() {
    setEditing(null)
    updateMember.reset()
  }

  function closeRemoveDialog() {
    setRemoving(null)
    removeOverride.reset()
  }

  async function saveOverride(roleId: string) {
    if (!editing) return
    try {
      const updated = await updateMember.mutateAsync({ userId: editing.user_id, roleId })
      toast.success(
        t("members.toast.projectRoleUpdated", {
          name: updated.name || updated.email,
          role: updated.role_name,
          project: project.key,
        }),
      )
      closeEditor()
    } catch {
      // The mutation error stays visible in the dialog.
    }
  }

  async function confirmRemove() {
    if (!removing) return
    try {
      await removeOverride.mutateAsync(removing.user_id)
      toast.success(
        t("members.toast.overrideRemoved", {
          name: removing.name || removing.email,
          project: project.key,
        }),
      )
      closeRemoveDialog()
    } catch {
      // The mutation error stays visible in the dialog.
    }
  }

  if (
    isNotFound(members.error) ||
    (project.can.update_members && isNotFound(roles.error))
  ) {
    return <NotFound />
  }

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>{t("projectSettings.members")}</CardTitle>
          <CardDescription>{t("projectSettings.membersDescription")}</CardDescription>
        </CardHeader>
        <CardContent>
          {members.isError && !members.data && (
            <div className="flex flex-col gap-3">
              <ErrorAlert error={members.error} />
              <Button variant="outline" onClick={() => void members.refetch()}>
                {t("common.retry")}
              </Button>
            </div>
          )}
          {!members.isError && !members.data && <Skeleton className="h-40 w-full" />}
          {members.data?.items.length === 0 && (
            <Empty>
              <EmptyHeader>
                <EmptyTitle>{t("projectSettings.emptyMembersTitle")}</EmptyTitle>
                <EmptyDescription>{t("projectSettings.emptyMembersDescription")}</EmptyDescription>
              </EmptyHeader>
            </Empty>
          )}
          {members.data && members.data.items.length > 0 && (
            <ul className="flex flex-col">
              {members.data.items.map((member, index) => {
                const canManage = project.can.update_members
                const blocked = canManage && !member.can.update
                const blockedDelete = canManage && member.is_override && !member.can.delete
                const statusVariant = statusVariants[member.status]

                return (
                  <li key={member.user_id}>
                    {index > 0 && <Separator className="my-4" />}
                    <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                      <div className="flex min-w-0 flex-col gap-2">
                        <div className="flex min-w-0 flex-wrap items-center gap-2">
                          <span className="break-words font-medium">
                            {member.name || member.email}
                          </span>
                          <Badge variant={statusVariant}>
                            {t(`projectSettings.status.${member.status}`)}
                          </Badge>
                        </div>
                        {member.name && (
                          <span className="break-all text-sm text-muted-foreground">
                            {member.email}
                          </span>
                        )}
                        <div className="flex flex-wrap items-center gap-2">
                          {member.is_override ? (
                            <Badge>{member.role_name}</Badge>
                          ) : (
                            <span>{member.role_name}</span>
                          )}
                          <span className="text-sm text-muted-foreground">
                            {t(
                              member.is_override
                                ? "projectSettings.projectOverride"
                                : "projectSettings.workspaceRole",
                            )}
                          </span>
                        </div>
                      </div>
                      {canManage && (
                        <div className="flex flex-col gap-2 sm:items-end">
                          <div className="flex flex-wrap gap-2">
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              disabled={!member.can.update || busy}
                              onClick={() => {
                                updateMember.reset()
                                setEditing(member)
                              }}
                            >
                              {t(
                                member.is_override
                                  ? "projectSettings.changeOverride"
                                  : "projectSettings.setOverride",
                              )}
                            </Button>
                            {member.is_override && (
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                disabled={!member.can.delete || busy}
                                onClick={() => {
                                  removeOverride.reset()
                                  setRemoving(member)
                                }}
                              >
                                {t("projectSettings.removeOverride")}
                              </Button>
                            )}
                          </div>
                          {(blocked || blockedDelete) && (
                            <span className="text-xs text-muted-foreground">
                              {t("projectSettings.permissionBlocked")}
                            </span>
                          )}
                        </div>
                      )}
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
          {members.data && members.isError && (
            <div className="mt-4 flex flex-col gap-2">
              <ErrorAlert error={members.error} />
              <Button variant="outline" onClick={() => void members.refetch()}>
                {t("common.retry")}
              </Button>
            </div>
          )}
          {roles.isError && !isNotFound(roles.error) && !editing && (
            <div className="mt-4 flex flex-col gap-2">
              <ErrorAlert error={roles.error} />
              <Button variant="outline" onClick={() => void roles.refetch()}>
                {t("common.retry")}
              </Button>
            </div>
          )}
        </CardContent>
      </Card>
      {editing && (
        <OverrideDialog
          member={editing}
          project={project}
          roles={roles.data?.items ?? []}
          isLoading={roles.isLoading}
          error={roles.error}
          onRetry={() => void roles.refetch()}
          onRoleChange={() => updateMember.reset()}
          onSave={saveOverride}
          isPending={updateMember.isPending}
          mutationError={updateMember.error}
          onClose={closeEditor}
        />
      )}
      {removing && (
        <RemoveOverrideDialog
          member={removing}
          project={project}
          isPending={removeOverride.isPending}
          error={removeOverride.error}
          onRemove={confirmRemove}
          onClose={closeRemoveDialog}
        />
      )}
    </>
  )
}
