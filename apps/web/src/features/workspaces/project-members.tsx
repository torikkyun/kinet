import { useState } from "react"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
import type { Project, ProjectMember } from "@/api/endpoints/projects"
import { ErrorAlert } from "@/components/error-alert"
import { statusVariants } from "@/components/member-status-variants"
import { NotFound } from "@/components/not-found"
import { OverrideDialog, RemoveOverrideDialog } from "@/components/override-dialogs"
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
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty"
import { Separator } from "@/components/ui/separator"
import { Skeleton } from "@/components/ui/skeleton"
import { useAssignableRoles, useProjectMembers } from "@/hooks/use-projects"

function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404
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
  const [editing, setEditing] = useState<ProjectMember | null>(null)
  const [removing, setRemoving] = useState<ProjectMember | null>(null)
  const busy = editing !== null || removing !== null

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
                            {t(`members.status.${member.status}`)}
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
                                ? "members.projectOverride"
                                : "members.workspaceRole",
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
                              onClick={() => setEditing(member)}
                            >
                              {t(
                                member.is_override
                                  ? "members.changeOverrideShort"
                                  : "members.setOverrideShort",
                              )}
                            </Button>
                            {member.is_override && (
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                disabled={!member.can.delete || busy}
                                onClick={() => setRemoving(member)}
                              >
                                {t("members.removeOverride")}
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
          workspaceSlug={workspaceSlug}
          member={editing}
          project={project}
          onClose={() => setEditing(null)}
        />
      )}
      {removing && (
        <RemoveOverrideDialog
          workspaceSlug={workspaceSlug}
          member={removing}
          project={project}
          onClose={() => setRemoving(null)}
        />
      )}
    </>
  )
}
