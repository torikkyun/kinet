import { useState, type FormEvent } from "react"
import { useNavigate } from "@tanstack/react-router"
import { useQueryClient } from "@tanstack/react-query"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
import type { MemberProjectRead, WorkspaceMember } from "@/api/endpoints/members"
import type { AssignableRole, Project } from "@/api/endpoints/projects"
import type { components } from "@/api/schema.gen"
import { queryKeys } from "@/api/query-keys"
import { getApiFieldErrors } from "@/api/field-errors"
import { ErrorAlert } from "@/components/error-alert"
import { NotFound } from "@/components/not-found"
import { RoleSelect } from "@/components/role-select"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@/components/ui/alert-dialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Separator } from "@/components/ui/separator"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"
import { useAssignableRoles, useRemoveProjectOverride, useUpdateProjectMember } from "@/hooks/use-projects"
import { useMe } from "@/hooks/use-me"

import { useRemoveMember, useUpdateMember } from "../hooks/use-members"
import { MemberEmailStatus, MemberStatus } from "./member-status"

function projectRoleLabel(
  memberProject: MemberProjectRead,
  t: ReturnType<typeof useTranslation>["t"],
) {
  if (!memberProject.has_access && !memberProject.is_override) {
    return <span className="text-muted-foreground">{t("members.noProjectAccess")}</span>
  }
  if (!memberProject.role_name) {
    return <span className="text-muted-foreground">{t("members.noRole")}</span>
  }
  return memberProject.is_override ? (
    <Badge>{memberProject.role_name}</Badge>
  ) : (
    <span>{memberProject.role_name}</span>
  )
}

type ProjectMemberWithIdentity = MemberProjectRead &
  Pick<WorkspaceMember, "user_id" | "name" | "email">

function OverrideRoleDialog({
  workspaceSlug,
  project,
  member,
  onClose,
}: {
  workspaceSlug: string
  project: Project
  member: ProjectMemberWithIdentity
  onClose: () => void
}) {
  const { t } = useTranslation()
  const roles = useAssignableRoles(workspaceSlug, project.key)
  const update = useUpdateProjectMember(workspaceSlug, project.key)
  const [roleId, setRoleId] = useState<string | null>(null)
  const fieldErrors = getApiFieldErrors(update.error)
  const options = roles.data?.items.filter(
    (role) => !member.is_override || role.id !== member.role_id,
  ) ?? []

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!roleId || update.isPending) return
    try {
      const updated = await update.mutateAsync({ userId: member.user_id, roleId })
      toast.success(
        t("members.toast.projectRoleUpdated", {
          name: updated.name || updated.email,
          role: updated.role_name,
          project: project.key,
        }),
      )
      onClose()
    } catch {
      // Keep the selected role and mutation error visible.
    }
  }

  if (roles.error instanceof ApiError && roles.error.status === 404) {
    return <NotFound />
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !update.isPending) onClose()
      }}
    >
      <DialogContent>
        <form onSubmit={submit} className="contents">
          <DialogHeader>
            <DialogTitle>
              {t(member.is_override ? "members.changeOverride" : "members.setOverride", {
                project: project.key,
              })}
            </DialogTitle>
            <DialogDescription>
              {t("members.overrideDescription", { project: project.name })}
            </DialogDescription>
          </DialogHeader>
          <FieldGroup>
            <Field data-invalid={fieldErrors.has("role_id") || undefined}>
              <FieldLabel htmlFor="member-override-role">
                {t("members.roleFor", { name: member.name || member.email, project: project.name })}
              </FieldLabel>
              {roles.isLoading ? (
                <Skeleton className="h-10 w-full" />
              ) : (
                <RoleSelect
                  id="member-override-role"
                  roles={options}
                  value={roleId}
                  onValueChange={(value) => {
                    setRoleId(value)
                    update.reset()
                  }}
                  placeholder={t("projectSettings.chooseRole")}
                  disabled={roles.isError || roles.isFetching || update.isPending || options.length === 0}
                  ariaInvalid={fieldErrors.has("role_id")}
                />
              )}
              <FieldDescription role="status">
                {t("members.currentProjectRole", {
                  role: member.role_name ?? t("members.noRole"),
                  source: t(
                    member.is_override ? "members.projectOverride" : "members.workspaceRole",
                  ),
                })}
              </FieldDescription>
              {fieldErrors.has("role_id") && (
                <FieldError>{t("errors.VALIDATION_FAILED")}</FieldError>
              )}
              {!roles.isLoading && !roles.isError && options.length === 0 && (
                <FieldDescription>{t("projectSettings.noAssignableRoles")}</FieldDescription>
              )}
            </Field>
            {roles.isError && (
              <div className="flex flex-col gap-2">
                <ErrorAlert error={roles.error} />
                <Button type="button" variant="outline" onClick={() => void roles.refetch()}>
                  {t("common.retry")}
                </Button>
              </div>
            )}
            {update.isError && !fieldErrors.has("role_id") && <ErrorAlert error={update.error} />}
          </FieldGroup>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose} disabled={update.isPending}>
              {t("projects.cancel")}
            </Button>
            <Button type="submit" disabled={!roleId || roles.isLoading || roles.isError || update.isPending}>
              {update.isPending ? t("members.saving") : t("members.saveOverride")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function RemoveOverrideDialog({
  workspaceSlug,
  project,
  member,
  workspaceRoleName,
  onClose,
}: {
  workspaceSlug: string
  project: Project
  member: ProjectMemberWithIdentity
  workspaceRoleName: string | null
  onClose: () => void
}) {
  const { t } = useTranslation()
  const remove = useRemoveProjectOverride(workspaceSlug, project.key)

  async function confirm() {
    if (remove.isPending) return
    try {
      await remove.mutateAsync(member.user_id)
      toast.success(
        t("members.toast.overrideRemoved", {
          name: member.name || member.email,
          project: project.key,
        }),
      )
      onClose()
    } catch {
      // Keep the confirmation open so the API error is visible.
    }
  }

  return (
    <AlertDialog
      open
      onOpenChange={(open) => {
        if (!open && !remove.isPending) onClose()
      }}
    >
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>
            {t("members.removeOverrideTitle", { project: project.key })}
          </AlertDialogTitle>
          <AlertDialogDescription>
            {t("members.removeOverrideDescription", {
              role: member.role_name,
              fallback: workspaceRoleName ?? t("members.noRole"),
            })}
          </AlertDialogDescription>
        </AlertDialogHeader>
        {remove.isError && <ErrorAlert error={remove.error} />}
        <AlertDialogFooter>
          <AlertDialogCancel disabled={remove.isPending}>{t("projects.cancel")}</AlertDialogCancel>
          <Button
            type="button"
            variant="destructive"
            onClick={() => void confirm()}
            disabled={remove.isPending}
          >
            {remove.isPending ? t("members.removing") : t("members.removeOverride")}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}

export function MemberDetailSheet({
  workspaceSlug,
  workspace,
  projects,
  roles,
  rolesLoading,
  rolesError,
  onRetryRoles,
  member,
  resendPending,
  resendError,
  resendErrorUserId,
  onResend,
  onClose,
}: {
  workspaceSlug: string
  workspace: components["schemas"]["WorkspaceRead"]
  projects: Project[]
  roles: AssignableRole[]
  rolesLoading: boolean
  rolesError: unknown
  onRetryRoles: () => void
  member: WorkspaceMember
  resendPending: boolean
  resendError: unknown
  resendErrorUserId: string | undefined
  onResend: (userId: string) => void
  onClose: () => void
}) {
  const { t } = useTranslation()
  const me = useMe()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const updateMember = useUpdateMember(workspaceSlug)
  const removeMember = useRemoveMember(workspaceSlug)
  const [roleId, setRoleId] = useState<string | null>(member.role_id ?? null)
  const [roleDialogProject, setRoleDialogProject] = useState<string | null>(null)
  const [removeDialogProject, setRemoveDialogProject] = useState<string | null>(null)
  const [confirmRevoke, setConfirmRevoke] = useState(false)
  const isSelf = member.user_id === me.data?.id
  const roleChanged = roleId !== (member.role_id ?? null)
  let workspaceRoleDescription = t("members.noWorkspaceRoleDescription")
  if (roleChanged) {
    workspaceRoleDescription = t("members.workspaceRoleAfterChange", {
      role: roles.find((role) => role.id === roleId)?.name ?? t("members.noRole"),
    })
  } else if (member.role_id) {
    workspaceRoleDescription = t("members.workspaceRoleDescription", {
      role: member.role_name,
    })
  }
  const currentInviteError = resendErrorUserId === member.user_id ? resendError : null
  const selectedProjectMember = member.projects.find(
    (projectMember) =>
      projectMember.project_key === roleDialogProject ||
      projectMember.project_key === removeDialogProject,
  )
  const selectedProjectMemberWithIdentity = selectedProjectMember
    ? {
        ...selectedProjectMember,
        user_id: member.user_id,
        name: member.name,
        email: member.email,
      }
    : undefined
  const roleDialogProjectData = projects.find((project) => project.key === roleDialogProject)
  const removeDialogProjectData = projects.find((project) => project.key === removeDialogProject)

  async function moveAfterSelfChange() {
    const workspaces =
      queryClient.getQueryData<components["schemas"]["WorkspaceList"]>(queryKeys.workspaces)?.items ??
      []
    const current = workspaces.find((item) => item.slug === workspaceSlug)
    if (current?.can.read_members) return

    const destination = current ?? workspaces[0]
    if (destination) {
      await navigate({
        to: "/w/$workspaceSlug",
        params: { workspaceSlug: destination.slug },
        replace: true,
      })
    } else {
      await navigate({ to: "/", replace: true })
    }
  }

  async function saveWorkspaceRole() {
    if (
      !roleChanged ||
      !workspace.can.update_member ||
      !member.can.update ||
      updateMember.isPending
    ) return
    try {
      const updated = await updateMember.mutateAsync({ userId: member.user_id, roleId })
      toast.success(
        t("members.toast.workspaceRoleUpdated", {
          name: updated.name || updated.email,
          role: updated.role_name ?? t("members.noRole"),
        }),
      )
      if (isSelf) await moveAfterSelfChange()
    } catch {
      // Keep the selected role and mutation error visible.
    }
  }

  async function revokeMember() {
    if (removeMember.isPending) return
    try {
      await removeMember.mutateAsync(member.user_id)
      toast.success(
        t("members.toast.memberRevoked", { name: member.name || member.email }),
      )
      setConfirmRevoke(false)
      onClose()
      if (isSelf) await moveAfterSelfChange()
    } catch {
      // Keep the confirmation open so the API error is visible.
    }
  }

  return (
    <Sheet open onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="w-full sm:max-w-lg">
        <SheetHeader className="pr-12">
          <SheetTitle className="sr-only">{member.name || member.email}</SheetTitle>
          <SheetDescription className="sr-only">
            {t("members.detailDescription", { workspace: workspace.name })}
          </SheetDescription>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex min-w-0 flex-col gap-1">
              <span className="break-words font-medium">{member.name || member.email}</span>
              {member.name && (
                <span className="break-all text-xs text-muted-foreground">{member.email}</span>
              )}
            </div>
            <MemberStatus member={member} />
          </div>
        </SheetHeader>
        <div className="flex min-h-0 flex-1 flex-col gap-6 overflow-y-auto px-4 pb-4">
          {isSelf && (
            <Alert>
              <AlertTitle>{t("members.selfChangeTitle")}</AlertTitle>
              <AlertDescription>{t("members.selfChangeHint")}</AlertDescription>
            </Alert>
          )}
          {workspace.can.update_member && !member.can.update && (
            <Alert>
              <AlertTitle>{t("members.permissionBlockedTitle")}</AlertTitle>
              <AlertDescription>{t("members.permissionBlocked")}</AlertDescription>
            </Alert>
          )}
          {member.status === "invited" && (member.invite || member.can.resend_invite) && (
            <section className="flex flex-col gap-3">
              <div className="flex min-h-7 items-center justify-between gap-2">
                <h3 className="font-medium">{t("members.inviteEmail")}</h3>
                <MemberEmailStatus
                  member={member}
                  showResend
                  isPending={resendPending}
                  isGodmode={me.data?.is_godmode}
                  error={currentInviteError}
                  onResend={() => onResend(member.user_id)}
                />
              </div>
              <p className="text-sm text-muted-foreground">
                {member.invite?.status === "sending" && t("members.inviteSendingHint")}
                {member.invite?.status === "failed" && t("members.inviteFailedHint")}
                {!member.invite && member.can.resend_invite && t("members.inviteNeedsResendHint")}
              </p>
            </section>
          )}
          <section className="flex flex-col gap-3">
            <h3 className="font-medium">{t("members.workspaceRole")}</h3>
            {workspace.can.update_member ? (
              <Field>
                <FieldLabel htmlFor="member-workspace-role" className="sr-only">
                  {t("members.workspaceRole")}
                </FieldLabel>
                {rolesLoading ? (
                  <Skeleton className="h-10 w-full" />
                ) : rolesError != null ? (
                  <div className="flex flex-col gap-2">
                    <ErrorAlert error={rolesError} />
                    <Button type="button" variant="outline" onClick={onRetryRoles}>
                      {t("common.retry")}
                    </Button>
                  </div>
                ) : (
                  <RoleSelect
                    id="member-workspace-role"
                    roles={roles}
                    currentRole={
                      member.role_id && member.role_name
                        ? { id: member.role_id, name: member.role_name }
                        : undefined
                    }
                    value={roleId}
                    nullLabel={t("members.noRole")}
                    onValueChange={(value) => {
                      setRoleId(value)
                      updateMember.reset()
                    }}
                    disabled={!member.can.update || updateMember.isPending}
                  />
                )}
                <FieldDescription role="status">
                  {workspaceRoleDescription}
                </FieldDescription>
                {updateMember.isError && <ErrorAlert error={updateMember.error} />}
                {roleChanged && (
                  <div className="flex flex-wrap gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => {
                        setRoleId(member.role_id ?? null)
                        updateMember.reset()
                      }}
                      disabled={updateMember.isPending}
                    >
                      {t("projects.cancel")}
                    </Button>
                    <Button
                      type="button"
                      onClick={() => void saveWorkspaceRole()}
                      disabled={
                        !member.can.update ||
                        updateMember.isPending ||
                        rolesLoading ||
                        !!rolesError
                      }
                    >
                      {updateMember.isPending ? t("members.saving") : t("members.changeRole")}
                    </Button>
                  </div>
                )}
                {!roleChanged && !member.can.update && (
                  <Button type="button" disabled>
                    {t("members.changeRole")}
                  </Button>
                )}
              </Field>
            ) : (
              <p>
                {member.role_name ?? t("members.noRole")}
                <span className="text-muted-foreground">
                  {" · "}
                  {member.role_id
                    ? t("members.workspaceRoleDescription", { role: member.role_name })
                    : t("members.noWorkspaceRoleDescription")}
                </span>
              </p>
            )}
          </section>
          <section className="flex flex-col gap-3">
            <h3 className="font-medium">{t("members.projectRoles")}</h3>
            {member.projects.length === 0 ? (
              <p className="text-sm text-muted-foreground">{t("members.noVisibleProjects")}</p>
            ) : (
              <ul className="flex flex-col gap-3">
                {member.projects.map((projectMember, index) => {
                  const project = projects.find(
                    (item) => item.key === projectMember.project_key,
                  )
                  const canManageProject = project?.can.update_members ?? false
                  const blockedUpdate = canManageProject && !projectMember.can.update
                  const blockedDelete =
                    canManageProject && projectMember.is_override && !projectMember.can.delete

                  return (
                    <li key={projectMember.project_key} className="flex flex-col gap-3">
                      {index > 0 && <Separator />}
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex min-w-0 flex-col gap-1">
                          <span className="flex min-w-0 gap-2">
                            <span className="font-medium">{projectMember.project_key}</span>
                            <span className="truncate font-normal text-muted-foreground">
                              {projectMember.project_name}
                            </span>
                          </span>
                          <div className="flex flex-wrap items-center gap-2">
                            {projectRoleLabel(projectMember, t)}
                            <span className="text-xs text-muted-foreground">
                              {projectMember.is_override
                                ? t("members.projectOverride")
                                : t("members.workspaceRole")}
                            </span>
                          </div>
                        </div>
                        {canManageProject && (
                          <div className="flex flex-wrap gap-2">
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              disabled={!projectMember.can.update || !project}
                              onClick={() => setRoleDialogProject(projectMember.project_key)}
                              aria-label={t(
                                projectMember.is_override
                                  ? "members.changeOverride"
                                  : "members.setOverride",
                                { project: projectMember.project_key },
                              )}
                            >
                              {t(
                                projectMember.is_override
                                  ? "members.changeOverrideShort"
                                  : "members.setOverrideShort",
                              )}
                            </Button>
                            {projectMember.is_override && (
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                disabled={!projectMember.can.delete || !project}
                                onClick={() =>
                                  setRemoveDialogProject(projectMember.project_key)
                                }
                                aria-label={t("members.removeOverrideShort", {
                                  project: projectMember.project_key,
                                })}
                              >
                                {t("members.removeOverrideShort", {
                                  project: projectMember.project_key,
                                })}
                              </Button>
                            )}
                          </div>
                        )}
                      </div>
                      {(blockedUpdate || blockedDelete) && (
                        <p className="text-xs text-muted-foreground">
                          {t("members.permissionBlocked")}
                        </p>
                      )}
                    </li>
                  )
                })}
              </ul>
            )}
          </section>
        </div>
        {workspace.can.delete_member && (
          <SheetFooter>
            {!member.can.delete && (
              <p className="text-center text-xs text-muted-foreground">
                {t("members.permissionBlocked")}
              </p>
            )}
            <Button
              type="button"
              variant="destructive"
              disabled={!member.can.delete || removeMember.isPending}
              onClick={() => {
                removeMember.reset()
                setConfirmRevoke(true)
              }}
            >
              {t("members.revoke")}
            </Button>
          </SheetFooter>
        )}
      </SheetContent>
      {confirmRevoke && (
        <AlertDialog
          open
          onOpenChange={(open) => {
            if (!open && !removeMember.isPending) setConfirmRevoke(false)
          }}
        >
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>
                {t("members.revokeTitle", {
                  name: member.name || member.email,
                  workspace: workspace.name,
                })}
              </AlertDialogTitle>
              <AlertDialogDescription>{t("members.revokeDescription")}</AlertDialogDescription>
            </AlertDialogHeader>
            {removeMember.isError && <ErrorAlert error={removeMember.error} />}
            <AlertDialogFooter>
              <AlertDialogCancel disabled={removeMember.isPending}>
                {t("projects.cancel")}
              </AlertDialogCancel>
              <Button
                type="button"
                variant="destructive"
                onClick={() => void revokeMember()}
                disabled={removeMember.isPending}
              >
                {removeMember.isPending ? t("members.revoking") : t("members.revoke")}
              </Button>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      )}
      {roleDialogProject && roleDialogProjectData && selectedProjectMemberWithIdentity && (
        <OverrideRoleDialog
          workspaceSlug={workspaceSlug}
          project={roleDialogProjectData}
          member={selectedProjectMemberWithIdentity}
          onClose={() => setRoleDialogProject(null)}
        />
      )}
      {removeDialogProject &&
        removeDialogProjectData &&
        selectedProjectMemberWithIdentity && (
        <RemoveOverrideDialog
          workspaceSlug={workspaceSlug}
          project={removeDialogProjectData}
          member={selectedProjectMemberWithIdentity}
          workspaceRoleName={member.role_name ?? null}
          onClose={() => setRemoveDialogProject(null)}
        />
        )}
    </Sheet>
  )
}
