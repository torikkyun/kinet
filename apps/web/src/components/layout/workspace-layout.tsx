import { Link, Outlet, useParams } from "@tanstack/react-router"
import { SearchXIcon } from "lucide-react"
import { useTranslation } from "react-i18next"

import { ErrorAlert } from "@/components/error-alert"
import { Button } from "@/components/ui/button"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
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
  if (!workspace) {
    return (
      <Empty className="flex-1">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <SearchXIcon />
          </EmptyMedia>
          <EmptyTitle>{t("notFound.title")}</EmptyTitle>
          <EmptyDescription>{t("notFound.description")}</EmptyDescription>
        </EmptyHeader>
        <EmptyContent>
          <Button variant="outline" nativeButton={false} render={<Link to="/" />}>
            {t("notFound.backHome")}
          </Button>
        </EmptyContent>
      </Empty>
    )
  }

  return <Outlet />
}
