import { useTranslation } from "react-i18next"
import { BoxesIcon, ChevronsUpDownIcon } from "lucide-react"

import { SidebarMenu, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar"

// TODO(M1): thay bằng dropdown chọn workspace thật (dữ liệu từ /api/v1/workspaces).
export function WorkspaceSwitcher() {
  const { t } = useTranslation()

  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <SidebarMenuButton size="lg" disabled tooltip={t("workspaceSwitcher.tooltip")}>
          <div className="flex size-8 items-center justify-center rounded-lg bg-sidebar-accent text-sidebar-accent-foreground">
            <BoxesIcon />
          </div>
          <div className="grid flex-1 text-left text-sm leading-tight">
            <span className="truncate font-medium">{t("workspaceSwitcher.label")}</span>
            <span className="truncate text-xs text-muted-foreground">
              {t("workspaceSwitcher.hint")}
            </span>
          </div>
          <ChevronsUpDownIcon className="ml-auto" />
        </SidebarMenuButton>
      </SidebarMenuItem>
    </SidebarMenu>
  )
}
