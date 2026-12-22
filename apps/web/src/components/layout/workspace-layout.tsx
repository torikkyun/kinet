import { Outlet, useParams } from "@tanstack/react-router"
import { ArchiveIcon } from "lucide-react"
import { useTranslation } from "react-i18next"

import { ErrorAlert } from "@/components/error-alert"
import { NotFound } from "@/components/not-found"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { useWorkspaces } from "@/hooks/use-workspaces"

export function WorkspaceLayout() {
  const { t } = useTranslation()
  const { workspaceSlug } = useParams({ strict: false }) as { workspaceSlug?: string }
  const workspaces = useWorkspaces()

  if (!workspaces.data) {
    if (workspaces.isError) {
      return (
        <div className="flex flex-col gap-3">
          <ErrorAlert error={workspaces.error} />
          <Button variant="outline" onClick={() => void workspaces.refetch()}>
            {t("common.retry")}
          </Button>
        </div>
      )
    }
    return <Skeleton className="h-64 w-full" />
  }

  const workspace = workspaces.data.items.find((item) => item.slug === workspaceSlug)
  if (!workspace) return <NotFound />

  return (
    <>
      {workspace.archived_at && (
        <Alert>
          <ArchiveIcon />
          <AlertTitle>{t("archive.workspaceNoticeTitle")}</AlertTitle>
          <AlertDescription>{t("archive.workspaceNoticeDescription")}</AlertDescription>
        </Alert>
      )}
      <Outlet />
    </>
  )
}
