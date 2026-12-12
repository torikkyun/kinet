import { Fragment } from "react"
import { useLocation } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb"
import { useCurrentWorkspace } from "@/hooks/use-current-workspace"

export function AppBreadcrumb() {
  const { t } = useTranslation()
  const pathname = useLocation({ select: (location) => location.pathname })
  const { workspace } = useCurrentWorkspace()
  const parts = pathname.split("/").filter(Boolean)
  const crumbs: string[] = []

  if (parts[0] === "god") {
    crumbs.push(t("breadcrumb.godmode"))
    if (parts[1]) crumbs.push(t(`godNav.${parts[1]}`, { defaultValue: parts[1] }))
  } else if (parts[0] === "w") {
    crumbs.push(workspace?.name ?? t("breadcrumb.workspace"))
    crumbs.push(
      parts[2]
        ? t(`workspaceNav.${parts[2]}`, { defaultValue: parts[2] })
        : t("workspaceNav.project")
    )
  } else if (parts[0] === "account") {
    crumbs.push(t("account.title"))
  } else {
    crumbs.push(t("nav.home"))
  }

  return (
    <Breadcrumb aria-label={t("breadcrumb.label")}>
      <BreadcrumbList>
        {crumbs.map((crumb, index) => (
          <Fragment key={`${crumb}-${index}`}>
            {index > 0 && <BreadcrumbSeparator />}
            <BreadcrumbItem>
              {index === crumbs.length - 1 ? (
                <BreadcrumbPage>{crumb}</BreadcrumbPage>
              ) : (
                <span className="truncate">{crumb}</span>
              )}
            </BreadcrumbItem>
          </Fragment>
        ))}
      </BreadcrumbList>
    </Breadcrumb>
  )
}
