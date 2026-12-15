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
    if (parts[1]) crumbs.push(t(`godNav.${parts[1]}`, { defaultValue: t("notFound.title") }))
  } else if (parts[0] === "w") {
    crumbs.push(workspace?.name ?? t("breadcrumb.workspace"))
    if (parts[2] === "p" && parts[3]) {
      crumbs.push(parts[3])
      crumbs.push(
        t(parts[4] === "settings" ? "projectSettings.title" : "notFound.title")
      )
    } else {
      crumbs.push(
        parts[2]
          ? t(`workspaceNav.${parts[2]}`, { defaultValue: t("notFound.title") })
          : t("workspaceNav.project")
      )
    }
  } else if (parts[0] === "account") {
    crumbs.push(t("account.title"))
  } else {
    crumbs.push(t("nav.home"))
  }

  return (
    <Breadcrumb className="min-w-0" aria-label={t("breadcrumb.label")}>
      <BreadcrumbList className="flex-nowrap">
        {crumbs.map((crumb, index) => (
          <Fragment key={`${crumb}-${index}`}>
            {index > 0 && <BreadcrumbSeparator />}
            <BreadcrumbItem className={index === crumbs.length - 1 ? "shrink-0" : "min-w-0"}>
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
