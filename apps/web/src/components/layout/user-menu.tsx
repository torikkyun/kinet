import { Link } from "@tanstack/react-router"
import { ChevronsUpDownIcon, LogOutIcon, UserIcon } from "lucide-react"
import { useTranslation } from "react-i18next"

import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Badge } from "@/components/ui/badge"
import { ErrorAlert } from "@/components/error-alert"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger
} from "@/components/ui/dropdown-menu"
import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar
} from "@/components/ui/sidebar"
import { useLogout } from "@/hooks/use-logout"
import { useMe } from "@/hooks/use-me"
import { useThemePreference } from "@/hooks/use-theme-preference"
import { useUpdateProfile } from "@/hooks/use-update-profile"
import { initials } from "@/lib/initials"
import { isLanguage, LANGUAGES } from "@/lib/i18n"
import { isThemePreference, THEME_PREFERENCES } from "@/lib/theme"

export function UserMenu() {
  const { t } = useTranslation()
  const me = useMe()
  const logout = useLogout()
  const updateProfile = useUpdateProfile()
  const theme = useThemePreference()
  const { isMobile } = useSidebar()

  if (!me.data) return null

  const user = me.data
  const name = user.name || user.email
  const block = (
    <>
      <Avatar>
        <AvatarFallback>{initials(name)}</AvatarFallback>
      </Avatar>
      <div className="grid flex-1 text-left text-sm leading-tight">
        <span className="truncate font-medium">{name}</span>
        <span className="truncate text-xs text-muted-foreground">{user.email}</span>
      </div>
    </>
  )

  return (
    <div className="flex flex-col gap-2">
      <SidebarMenu>
        <SidebarMenuItem>
          <DropdownMenu>
            <DropdownMenuTrigger
              render={
                <SidebarMenuButton
                  size="lg"
                  aria-label={t("userMenu.account", { name })}
                  className="aria-expanded:bg-sidebar-accent aria-expanded:text-sidebar-accent-foreground"
                />
              }
            >
              {block}
              <ChevronsUpDownIcon className="ml-auto" />
            </DropdownMenuTrigger>
            <DropdownMenuContent
              className="min-w-56"
              side={isMobile ? "bottom" : "right"}
              align="end"
              sideOffset={4}
            >
              <DropdownMenuGroup>
                <DropdownMenuLabel className="p-0 font-normal">
                  <div className="flex items-center gap-2 px-1 py-1.5 text-left text-sm">
                    {block}
                    {user.is_godmode && <Badge variant="secondary">{t("userMenu.godmode")}</Badge>}
                  </div>
                </DropdownMenuLabel>
              </DropdownMenuGroup>
              <DropdownMenuSeparator />
              <DropdownMenuGroup>
                <DropdownMenuItem render={<Link to="/account" />}>
                  <UserIcon />
                  {t("userMenu.profile")}
                </DropdownMenuItem>
              </DropdownMenuGroup>
              <DropdownMenuSeparator />
              <DropdownMenuSub>
                <DropdownMenuSubTrigger>{t("userMenu.language")}</DropdownMenuSubTrigger>
                <DropdownMenuSubContent>
                  <DropdownMenuRadioGroup
                    value={user.locale}
                    onValueChange={(value) => {
                      if (isLanguage(value)) updateProfile.mutate({ locale: value })
                    }}
                  >
                    {LANGUAGES.map((language) => (
                      <DropdownMenuRadioItem
                        key={language}
                        value={language}
                        closeOnClick
                        disabled={updateProfile.isPending}
                      >
                        {t(`language.${language}`)}
                      </DropdownMenuRadioItem>
                    ))}
                  </DropdownMenuRadioGroup>
                </DropdownMenuSubContent>
              </DropdownMenuSub>
              <DropdownMenuSeparator />
              <DropdownMenuSub>
                <DropdownMenuSubTrigger>{t("userMenu.theme")}</DropdownMenuSubTrigger>
                <DropdownMenuSubContent>
                  <DropdownMenuRadioGroup
                    value={theme.preference}
                    onValueChange={(value) => {
                      if (isThemePreference(value)) theme.setPreference(value)
                    }}
                  >
                    {THEME_PREFERENCES.map((preference) => (
                      <DropdownMenuRadioItem key={preference} value={preference} closeOnClick>
                        {t(`theme.${preference}`)}
                      </DropdownMenuRadioItem>
                    ))}
                  </DropdownMenuRadioGroup>
                </DropdownMenuSubContent>
              </DropdownMenuSub>
              <DropdownMenuSeparator />
              <DropdownMenuGroup>
                <DropdownMenuItem
                  disabled={logout.isPending}
                  closeOnClick={false}
                  onClick={() => logout.mutate()}
                >
                  <LogOutIcon />
                  {t("userMenu.logout")}
                </DropdownMenuItem>
                {logout.isError && <ErrorAlert error={logout.error} />}
              </DropdownMenuGroup>
            </DropdownMenuContent>
          </DropdownMenu>
        </SidebarMenuItem>
      </SidebarMenu>
      {updateProfile.isError && (
        <div className="px-2 group-data-[collapsible=icon]:w-64">
          <ErrorAlert error={updateProfile.error} />
        </div>
      )}
    </div>
  )
}
