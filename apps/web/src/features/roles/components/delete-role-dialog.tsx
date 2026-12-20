import { Link } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
import type { WorkspaceRole } from "@/api/endpoints/roles"
import { ErrorAlert } from "@/components/error-alert"
import { Button, buttonVariants } from "@/components/ui/button"
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"

export function DeleteRoleDialog({
  role,
  workspaceSlug,
  error,
  pending,
  onClose,
  onConfirm,
}: {
  role: WorkspaceRole
  workspaceSlug: string
  error: unknown
  pending: boolean
  onClose: () => void
  onConfirm: () => void
}) {
  const { t } = useTranslation()
  const roleInUse = error instanceof ApiError && error.code === "ROLE_IN_USE"

  return (
    <AlertDialog
      open
      onOpenChange={(open) => {
        if (!open && !pending) onClose()
      }}
    >
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>
            {roleInUse
              ? t("roles.deleteBlockedTitle", { role: role.name })
              : t("roles.deleteTitle", { role: role.name })}
          </AlertDialogTitle>
          <AlertDialogDescription>
            {roleInUse
              ? role.workspace_member_count + role.override_count > 0
                ? t("roles.deleteBlockedCounts", {
                    workspaceCount: role.workspace_member_count,
                    overrideCount: role.override_count,
                  })
                : t("roles.deleteBlockedDescription")
              : t("roles.deleteDescription")}
          </AlertDialogDescription>
        </AlertDialogHeader>
        {error !== null && error !== undefined && !roleInUse && (
          <ErrorAlert error={error} />
        )}
        <AlertDialogFooter>
          <AlertDialogCancel disabled={pending} onClick={onClose}>
            {roleInUse ? t("common.close") : t("roles.cancel")}
          </AlertDialogCancel>
          {roleInUse && (
            <Link
              to="/w/$workspaceSlug/members"
              params={{ workspaceSlug }}
              className={buttonVariants({ variant: "outline" })}
            >
              {t("roles.viewAssignedMembers")}
            </Link>
          )}
          {!roleInUse && (
            <Button
              variant="destructive"
              disabled={pending}
              onClick={onConfirm}
            >
              {t("roles.delete")}
            </Button>
          )}
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
