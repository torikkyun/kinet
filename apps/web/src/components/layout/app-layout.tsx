import { useEffect, useRef } from "react"
import { Outlet, useLocation, useNavigate } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import { AppBreadcrumb } from "@/components/layout/app-breadcrumb"
import { AppSidebar } from "@/components/layout/app-sidebar"
import { ErrorAlert } from "@/components/error-alert"
import { Button } from "@/components/ui/button"
import { Separator } from "@/components/ui/separator"
import { Skeleton } from "@/components/ui/skeleton"
import { SidebarInset, SidebarProvider, SidebarTrigger } from "@/components/ui/sidebar"
import { isUnauthenticated, useMe } from "@/hooks/use-me"
import { useSetupStatus } from "@/hooks/use-setup-status"
import { isAuthPath } from "@/lib/redirect"

export function AppLayout() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const pathname = useLocation({ select: (location) => location.pathname })
  // D1: giữ cả query khi quay lại trang cũ sau khi hết phiên.
  const entryPath = useRef(
    typeof window === "undefined" ? pathname : window.location.pathname + window.location.search
  ).current
  const me = useMe()
  const setup = useSetupStatus()
  const unauthenticated = me.isError && isUnauthenticated(me.error)

  useEffect(() => {
    if (!unauthenticated || setup.isPending || isAuthPath(pathname)) return
    if (setup.data && !setup.data.closed) {
      void navigate({ to: "/setup", replace: true })
      return
    }
    void navigate({ to: "/login", search: { redirect: entryPath }, replace: true })
  }, [unauthenticated, setup.isPending, setup.data, pathname, entryPath, navigate])

  if (unauthenticated) return <AppLoading />

  if (!me.data) {
    if (me.isError) {
      return (
        <div className="flex min-h-svh items-center justify-center p-6">
          <div className="flex w-full max-w-sm flex-col gap-3">
            <ErrorAlert error={me.error} />
            <Button variant="outline" onClick={() => void me.refetch()}>
              {t("common.retry")}
            </Button>
          </div>
        </div>
      )
    }
    return <AppLoading />
  }

  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset className="min-w-0">
        <header className="flex h-12 shrink-0 items-center gap-2 border-b px-4">
          <SidebarTrigger aria-label={t("sidebar.toggle")} />
          <Separator orientation="vertical" className="mr-2 data-vertical:h-4 data-vertical:self-auto" />
          <AppBreadcrumb />
        </header>
        <div className="flex min-w-0 flex-1 flex-col gap-6 p-4 md:p-6">
          <Outlet />
        </div>
      </SidebarInset>
    </SidebarProvider>
  )
}

function AppLoading() {
  return (
    <div className="flex min-h-svh">
      <Skeleton className="hidden w-64 md:block" />
      <div className="flex flex-1 flex-col gap-4 p-6">
        <Skeleton className="h-8 w-56" />
        <Skeleton className="h-64 w-full" />
      </div>
    </div>
  )
}
