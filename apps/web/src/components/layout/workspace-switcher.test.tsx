import { cleanup, render, screen, within } from "@testing-library/react"
import { cloneElement, isValidElement, type ReactNode } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { WorkspaceSwitcher } from "@/components/layout/workspace-switcher"
import { i18n } from "@/lib/i18n"

type SwitcherWorkspace = { slug: string; name: string; archived_at: string | null }

const state = vi.hoisted(() => {
  const initialWorkspace = undefined as SwitcherWorkspace | undefined
  return {
    workspace: initialWorkspace,
    workspaces: {
      data: {
        items: [] as SwitcherWorkspace[],
      },
    },
  }
})

vi.mock("@tanstack/react-router", () => ({
  useNavigate: () => vi.fn(),
}))

vi.mock("@/hooks/use-current-workspace", () => ({
  useCurrentWorkspace: () => state,
}))

vi.mock("@/components/ui/sidebar", () => ({
  SidebarMenu: ({ children }: { children: ReactNode }) => <ul>{children}</ul>,
  SidebarMenuItem: ({ children }: { children: ReactNode }) => <li>{children}</li>,
  SidebarMenuButton: ({
    children,
    tooltip: _tooltip,
    ...props
  }: {
    children: ReactNode
    tooltip?: unknown
  }) => (
    <button type="button" {...props}>
      {children}
    </button>
  ),
  useSidebar: () => ({ isMobile: false }),
}))

vi.mock("@/components/ui/dropdown-menu", () => ({
  DropdownMenu: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  DropdownMenuTrigger: ({
    children,
    render,
  }: {
    children: ReactNode
    render?: ReactNode
  }) =>
    isValidElement(render) ? (
      cloneElement(render, undefined, children)
    ) : (
      <button type="button">{children}</button>
    ),
  DropdownMenuContent: ({ children }: { children: ReactNode }) => (
    <div data-testid="switcher-content">{children}</div>
  ),
  DropdownMenuLabel: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  DropdownMenuRadioGroup: ({
    children,
    value,
  }: {
    children: ReactNode
    value: string
  }) => <div data-value={value}>{children}</div>,
  DropdownMenuRadioItem: ({
    children,
    value,
  }: {
    children: ReactNode
    value: string
  }) => (
    <div data-testid="switcher-item" data-value={value}>
      {children}
    </div>
  ),
}))

const NOW = "2026-12-20T03:00:00Z"
const acme = { slug: "acme", name: "Acme", archived_at: null }
const gamma = { slug: "gamma", name: "Gamma", archived_at: NOW }

afterEach(() => {
  cleanup()
})

describe("WorkspaceSwitcher", () => {
  beforeEach(() => {
    i18n.changeLanguage("en")
  })

  it("shows the current archived workspace name but excludes it from the list", () => {
    state.workspace = gamma
    state.workspaces = { data: { items: [acme, gamma] } }

    render(<WorkspaceSwitcher />)

    expect(
      screen.getByRole("button", { name: "Change workspace, currently Gamma" }),
    ).not.toBeNull()
    const content = screen.getByTestId("switcher-content")
    const items = within(content).getAllByTestId("switcher-item")
    expect(items.map((item) => item.getAttribute("data-value"))).toEqual(["acme"])
    expect(within(content).queryByText("Gamma")).toBeNull()
  })

  it("keeps showing an archived current workspace when no active workspace is left", () => {
    state.workspace = gamma
    state.workspaces = { data: { items: [gamma] } }

    render(<WorkspaceSwitcher />)

    expect(
      screen.getByRole("button", { name: "Change workspace, currently Gamma" }),
    ).not.toBeNull()
    expect(screen.queryByText(i18n.t("workspaceSwitcher.empty"))).toBeNull()
  })
})
