import { Navigate } from "@tanstack/react-router"
import { PackageOpenIcon } from "lucide-react"
import { useTranslation } from "react-i18next"

import { ErrorAlert } from "@/components/error-alert"
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import { useWorkspaces } from "@/hooks/use-workspaces"

export function HomePage() {
  const { t } = useTranslation()
  const workspaces = useWorkspaces()

  if (workspaces.isPending) return <Skeleton className="h-64 w-full" />
  if (workspaces.isError) return <ErrorAlert error={workspaces.error} />

  const first = workspaces.data.items[0]
  if (!first) {
    return (
      <Empty className="flex-1">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <PackageOpenIcon />
          </EmptyMedia>
          <EmptyTitle>{t("home.title")}</EmptyTitle>
          <EmptyDescription>{t("home.description")}</EmptyDescription>
        </EmptyHeader>
      </Empty>
    )
  }

  return <Navigate to="/w/$workspaceSlug" params={{ workspaceSlug: first.slug }} replace />
}
