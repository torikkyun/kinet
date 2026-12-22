import { useNavigate } from "@tanstack/react-router"
import { BoxesIcon, ChevronsUpDownIcon } from "lucide-react"
import { useTranslation } from "react-i18next"

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar"
import { Skeleton } from "@/components/ui/skeleton"
import { useCurrentWorkspace } from "@/hooks/use-current-workspace"

export function WorkspaceSwitcher() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { isMobile } = useSidebar()
  const { workspace, workspaces } = useCurrentWorkspace()
  const items = (workspaces.data?.items ?? []).filter((item) => !item.archived_at)

  if (!workspaces.data) {
    if (workspaces.isError) return null
    return (
      <SidebarMenu>
        <SidebarMenuItem>
          <SidebarMenuButton size="lg" aria-disabled>
            <Skeleton className="size-8" />
            <Skeleton className="h-4 flex-1" />
          </SidebarMenuButton>
        </SidebarMenuItem>
      </SidebarMenu>
    )
  }

  if (items.length === 0 && !workspace) {
    return (
      <SidebarMenu>
        <SidebarMenuItem>
          <SidebarMenuButton size="lg" aria-disabled tooltip={t("workspaceSwitcher.tooltip")}>
            <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-sidebar-accent text-sidebar-accent-foreground">
              <BoxesIcon />
            </div>
            <div className="grid min-w-0 flex-1 text-left text-sm leading-tight">
              <span className="truncate font-medium">{t("workspaceSwitcher.empty")}</span>
              <span className="truncate text-xs text-muted-foreground">
                {t("workspaceSwitcher.emptyHint")}
              </span>
            </div>
          </SidebarMenuButton>
        </SidebarMenuItem>
      </SidebarMenu>
    )
  }

  const name = workspace?.name ?? t("workspaceSwitcher.tooltip")

  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <SidebarMenuButton
                size="lg"
                aria-label={t("workspaceSwitcher.change", { name })}
              />
            }
          >
            <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-sidebar-accent text-sidebar-accent-foreground">
              <BoxesIcon />
            </div>
            <div className="grid min-w-0 flex-1 text-left text-sm leading-tight">
              <span className="truncate font-medium">{name}</span>
              {workspace && (
                <span className="truncate text-xs text-muted-foreground">{workspace.slug}</span>
              )}
            </div>
            <ChevronsUpDownIcon className="ml-auto" />
          </DropdownMenuTrigger>
          <DropdownMenuContent
            className="min-w-64"
            side={isMobile ? "bottom" : "right"}
            align="start"
          >
            <DropdownMenuRadioGroup
              value={workspace?.slug ?? ""}
              onValueChange={(value) => {
                if (typeof value !== "string") return
                void navigate({
                  to: "/w/$workspaceSlug",
                  params: { workspaceSlug: value },
                })
              }}
            >
              <DropdownMenuLabel>{t("workspaceSwitcher.groupLabel")}</DropdownMenuLabel>
              {items.map((item) => (
                <DropdownMenuRadioItem key={item.slug} value={item.slug} closeOnClick>
                  <div className="grid min-w-0 leading-tight">
                    <span className="truncate font-medium">{item.name}</span>
                    <span className="truncate text-xs text-muted-foreground">{item.slug}</span>
                  </div>
                </DropdownMenuRadioItem>
              ))}
            </DropdownMenuRadioGroup>
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    </SidebarMenu>
  )
}
