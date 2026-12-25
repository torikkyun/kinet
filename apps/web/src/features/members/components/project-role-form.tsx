import { useState } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import type { MemberProjectRead, WorkspaceMember } from "@/api/endpoints/members"
import type { Project } from "@/api/endpoints/projects"
import { ErrorAlert } from "@/components/error-alert"
import { RoleSelect } from "@/components/role-select"
import { Button } from "@/components/ui/button"
import { FieldLabel } from "@/components/ui/field"
import { Skeleton } from "@/components/ui/skeleton"
import { useAssignableRoles, useUpdateProjectMember } from "@/hooks/use-projects"

// Picks a project role for one member row; nothing is saved until the user presses save.
export function ProjectRoleForm({
  workspaceSlug,
  project,
  member,
  memberProject,
  disabled,
}: {
  workspaceSlug: string
  project: Project
  member: Pick<WorkspaceMember, "user_id" | "name" | "email">
  memberProject: MemberProjectRead
  disabled: boolean
}) {
  const { t } = useTranslation()
  const roles = useAssignableRoles(workspaceSlug, project.key)
  const update = useUpdateProjectMember(workspaceSlug, project.key)
  const [roleId, setRoleId] = useState<string | null>(null)
  const options =
    roles.data?.items.filter(
      (role) => !memberProject.is_override || role.id !== memberProject.role_id,
    ) ?? []

  async function save() {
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
      setRoleId(null)
    } catch {
      // The mutation error stays visible in this row.
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <FieldLabel htmlFor={`member-project-role-${project.key}`} className="sr-only">
          {t("members.roleFor", { name: member.name || member.email, project: project.name })}
        </FieldLabel>
        {roles.isLoading ? (
          <Skeleton className="h-8 w-full sm:w-56" />
        ) : (
          <RoleSelect
            id={`member-project-role-${project.key}`}
            roles={options}
            value={roleId}
            onValueChange={(value) => {
              setRoleId(value)
              update.reset()
            }}
            placeholder={t("members.chooseRole")}
            disabled={
              disabled || roles.isError || roles.isFetching || update.isPending || options.length === 0
            }
          />
        )}
        {roleId && (
          <Button type="button" size="sm" onClick={() => void save()} disabled={update.isPending}>
            {update.isPending ? t("common.saving") : t("members.saveOverride")}
          </Button>
        )}
      </div>
      {roles.isError && <ErrorAlert error={roles.error} />}
      {update.isError && <ErrorAlert error={update.error} />}
    </div>
  )
}
