import { useEffect, useLayoutEffect, useRef, useState } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import type { MemberProjectRead, WorkspaceMember } from "@/api/endpoints/members"
import type { Project } from "@/api/endpoints/projects"
import { ErrorAlert } from "@/components/error-alert"
import { RoleSelect } from "@/components/role-select"
import { Button } from "@/components/ui/button"
import { FieldLabel } from "@/components/ui/field"
import { Skeleton } from "@/components/ui/skeleton"
import { focusSubmitAfterRender } from "@/lib/focus"
import { useAssignableRoles, useUpdateProjectMember } from "@/hooks/use-projects"

// Mounted only while its row is open, so the role list loads on open, not when the sheet opens.
export function ProjectRoleForm({
  workspaceSlug,
  project,
  member,
  memberProject,
  onDone,
}: {
  workspaceSlug: string
  project: Project
  member: Pick<WorkspaceMember, "user_id" | "name" | "email">
  memberProject: MemberProjectRead
  onDone: () => void
}) {
  const { t } = useTranslation()
  const selectId = `member-project-role-${project.key}`
  const roles = useAssignableRoles(workspaceSlug, project.key)
  const update = useUpdateProjectMember(workspaceSlug, project.key)
  const [roleId, setRoleId] = useState<string | null>(null)
  const formRef = useRef<HTMLFormElement>(null)
  const options =
    roles.data?.items.filter(
      (role) => !memberProject.is_override || role.id !== memberProject.role_id,
    ) ?? []

  // Focus the form before Base UI handles the row button leaving the DOM, or focus falls to body.
  useLayoutEffect(() => formRef.current?.focus(), [])

  useEffect(() => {
    if (!roles.isLoading) document.getElementById(selectId)?.focus()
  }, [roles.isLoading, selectId])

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
      onDone()
    } catch {
      // The error stays in this row and the selected role stays put; focus goes to save to retry.
      if (formRef.current) focusSubmitAfterRender(formRef.current)
    }
  }

  return (
    <form
      ref={formRef}
      tabIndex={-1}
      className="flex flex-col gap-2 outline-none"
      onSubmit={(event) => {
        event.preventDefault()
        void save()
      }}
    >
      <div className="flex flex-wrap items-center gap-2">
        <FieldLabel htmlFor={selectId} className="sr-only">
          {t("members.roleFor", { name: member.name || member.email, project: project.name })}
        </FieldLabel>
        {roles.isLoading ? (
          <Skeleton className="h-8 w-full sm:w-56" />
        ) : (
          <RoleSelect
            id={selectId}
            roles={options}
            value={roleId}
            onValueChange={(value) => {
              setRoleId(value)
              update.reset()
            }}
            placeholder={t("members.chooseRole")}
            disabled={roles.isError || roles.isFetching || update.isPending || options.length === 0}
          />
        )}
        <div className="flex gap-2">
          <Button type="submit" size="sm" disabled={!roleId || roles.isError || update.isPending}>
            {update.isPending ? t("common.saving") : t("members.saveOverride")}
          </Button>
          <Button type="button" size="sm" variant="outline" onClick={onDone} disabled={update.isPending}>
            {t("projects.cancel")}
          </Button>
        </div>
      </div>
      {roles.isError && <ErrorAlert error={roles.error} />}
      {update.isError && <ErrorAlert error={update.error} />}
    </form>
  )
}
