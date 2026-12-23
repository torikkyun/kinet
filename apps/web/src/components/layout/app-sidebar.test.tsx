import { cleanup, render, screen } from "@testing-library/react"
import type { ReactNode } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { AppSidebar } from "@/components/layout/app-sidebar"
import { SidebarProvider } from "@/components/ui/sidebar"
import { i18n } from "@/lib/i18n"

const state = vi.hoisted(() => ({ can: {} as Record<string, boolean> }))

vi.mock("@tanstack/react-router", () => ({
  Link: ({ children, to }: { children?: ReactNode; to: string }) => <a href={to}>{children}</a>,
  useLocation: () => "/w/acme",
}))
vi.mock("@/components/layout/user-menu", () => ({ UserMenu: () => null }))
vi.mock("@/components/layout/workspace-switcher", () => ({ WorkspaceSwitcher: () => null }))
vi.mock("@/hooks/use-mobile", () => ({ useIsMobile: () => false }))
vi.mock("@/hooks/use-me", () => ({ useMe: () => ({ data: { is_godmode: false } }) }))
vi.mock("@/hooks/use-current-workspace", () => ({
  useCurrentWorkspace: () => ({ workspace: { slug: "acme", can: state.can } }),
}))

afterEach(cleanup)

describe("AppSidebar workspace settings link", () => {
  beforeEach(() => void i18n.changeLanguage("en"))

  it.each([
    ["update only", { update: true, archive: false }, true],
    ["archived workspace, godmode can unarchive", { update: false, archive: true }, true],
    ["neither", { update: false, archive: false }, false],
  ])("%s", (_label, can, visible) => {
    state.can = can
    render(
      <SidebarProvider>
        <AppSidebar />
      </SidebarProvider>,
    )

    expect(screen.queryByText(i18n.t("workspaceNav.settings")) !== null).toBe(visible)
  })
})
