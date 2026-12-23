import { useEffect } from "react"
import { Link, useLocation } from "@tanstack/react-router"
import {
  FolderKanbanIcon,
  GlobeIcon,
  LayoutGridIcon,
  MailIcon,
  ScrollTextIcon,
  SettingsIcon,
  ShieldCheckIcon,
  UserCogIcon,
  UsersIcon,
} from "lucide-react"
import { useTranslation } from "react-i18next"

import { UserMenu } from "@/components/layout/user-menu"
import { WorkspaceSwitcher } from "@/components/layout/workspace-switcher"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
  useSidebar,
} from "@/components/ui/sidebar"
import { useCurrentWorkspace } from "@/hooks/use-current-workspace"
import { useMe } from "@/hooks/use-me"

export function AppSidebar() {
  const { t } = useTranslation()
  const pathname = useLocation({ select: (location) => location.pathname })
  const me = useMe()
  const { workspace } = useCurrentWorkspace()
  const { setOpenMobile } = useSidebar()
  const slug = workspace?.slug
  const at = (segment: string) => pathname === `/w/${slug}/${segment}`

  // S13: đổi trang trên mobile thì đóng menu trượt, nếu không nó che trang mới.
  useEffect(() => {
    setOpenMobile(false)
  }, [pathname, setOpenMobile])

  return (
    <Sidebar variant="floating" collapsible="icon">
      <SidebarHeader>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton size="lg" render={<Link to="/" />}>
              <Avatar>
                <AvatarFallback>K</AvatarFallback>
              </Avatar>
              <div className="grid flex-1 text-left text-sm leading-tight">
                <span className="truncate font-medium">{t("app.name")}</span>
                <span className="truncate text-xs text-muted-foreground">
                  {t("sidebar.tagline")}
                </span>
              </div>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
        <WorkspaceSwitcher />
      </SidebarHeader>
      <SidebarContent onClick={() => setOpenMobile(false)}>
        {workspace && (
          <SidebarGroup>
            <SidebarGroupLabel>{t("sidebar.workspaceGroup")}</SidebarGroupLabel>
            <SidebarGroupContent>
              <SidebarMenu>
                <SidebarMenuItem>
                  <SidebarMenuButton
                    render={<Link to="/w/$workspaceSlug" params={{ workspaceSlug: workspace.slug }} activeOptions={{ exact: true }} />}
                    isActive={
                      pathname === `/w/${workspace.slug}` ||
                      pathname.startsWith(`/w/${workspace.slug}/p/`)
                    }
                    tooltip={t("workspaceNav.project")}
                  >
                    <FolderKanbanIcon />
                    <span>{t("workspaceNav.project")}</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
                {workspace.can.read_members && (
                  <SidebarMenuItem>
                    <SidebarMenuButton
                      render={
                        <Link to="/w/$workspaceSlug/members" params={{ workspaceSlug: workspace.slug }} />
                      }
                      isActive={at("members")}
                      tooltip={t("workspaceNav.members")}
                    >
                      <UsersIcon />
                      <span>{t("workspaceNav.members")}</span>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                )}
                {workspace.can.read_roles && (
                  <SidebarMenuItem>
                    <SidebarMenuButton
                      render={
                        <Link to="/w/$workspaceSlug/roles" params={{ workspaceSlug: workspace.slug }} />
                      }
                      isActive={at("roles")}
                      tooltip={t("workspaceNav.roles")}
                    >
                      <ShieldCheckIcon />
                      <span>{t("workspaceNav.roles")}</span>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                )}
                {workspace.can.read_audit && (
                  <SidebarMenuItem>
                    <SidebarMenuButton
                      render={
                        <Link to="/w/$workspaceSlug/audit" params={{ workspaceSlug: workspace.slug }} />
                      }
                      isActive={at("audit")}
                      tooltip={t("workspaceNav.audit")}
                    >
                      <ScrollTextIcon />
                      <span>{t("workspaceNav.audit")}</span>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                )}
                {(workspace.can.update || workspace.can.archive) && (
                  <SidebarMenuItem>
                    <SidebarMenuButton
                      render={
                        <Link
                          to="/w/$workspaceSlug/settings"
                          params={{ workspaceSlug: workspace.slug }}
                        />
                      }
                      isActive={at("settings")}
                      tooltip={t("workspaceNav.settings")}
                    >
                      <SettingsIcon />
                      <span>{t("workspaceNav.settings")}</span>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                )}
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>
        )}
        {me.data?.is_godmode && (
          <SidebarGroup>
            <SidebarGroupLabel>{t("sidebar.godmodeGroup")}</SidebarGroupLabel>
            <SidebarGroupContent>
              <SidebarMenu>
                <SidebarMenuItem>
                  {/* Trùng tên với trang của workspace: nhãn và tooltip nói rõ đây là trang godmode. */}
                  <SidebarMenuButton
                    render={<Link to="/god/audit" />}
                    isActive={pathname === "/god/audit"}
                    aria-label={t("breadcrumb.godmodeAudit")}
                    tooltip={t("breadcrumb.godmodeAudit")}
                  >
                    <ScrollTextIcon />
                    <span>{t("godNav.audit")}</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
                <SidebarMenuItem>
                  <SidebarMenuButton
                    render={<Link to="/god/workspaces" />}
                    isActive={pathname === "/god/workspaces"}
                    tooltip={t("godNav.workspaces")}
                  >
                    <LayoutGridIcon />
                    <span>{t("godNav.workspaces")}</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
                <SidebarMenuItem>
                  <SidebarMenuButton
                    render={<Link to="/god/users" />}
                    isActive={pathname === "/god/users"}
                    tooltip={t("godNav.users")}
                  >
                    <UserCogIcon />
                    <span>{t("godNav.users")}</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
                <SidebarMenuItem>
                  <SidebarMenuButton
                    render={<Link to="/god/settings" />}
                    isActive={pathname === "/god/settings"}
                    tooltip={t("godNav.settings")}
                  >
                    <GlobeIcon />
                    <span>{t("godNav.settings")}</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
                <SidebarMenuItem>
                  <SidebarMenuButton
                    render={<Link to="/god/email" />}
                    isActive={pathname === "/god/email"}
                    tooltip={t("godNav.email")}
                  >
                    <MailIcon />
                    <span>{t("godNav.email")}</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>
        )}
      </SidebarContent>
      <SidebarFooter>
        <UserMenu />
      </SidebarFooter>
      <SidebarRail aria-label={t("sidebar.rail")} title={t("sidebar.rail")} />
    </Sidebar>
  )
}
