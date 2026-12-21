import { cleanup, render, screen } from "@testing-library/react"
import type { ReactNode } from "react"
import { afterEach, describe, expect, it, vi } from "vitest"

import { GodmodeLayout } from "@/components/layout/godmode-layout"
import { i18n } from "@/lib/i18n"

const state = vi.hoisted(() => ({ isGodmode: false }))

vi.mock("@tanstack/react-router", () => ({
  Link: ({ children, to }: { children: ReactNode; to: string }) => (
    <a href={to}>{children}</a>
  ),
  Outlet: () => <p>Protected page</p>,
}))

vi.mock("@/hooks/use-me", () => ({
  useMe: () => ({ data: { is_godmode: state.isGodmode } }),
}))

afterEach(cleanup)

describe("GodmodeLayout access", () => {
  it("shows not found to users without godmode", () => {
    state.isGodmode = false
    i18n.changeLanguage("en")

    render(<GodmodeLayout />)

    expect(screen.getByText(i18n.t("notFound.title"))).not.toBeNull()
    expect(screen.queryByText("Protected page")).toBeNull()
  })

  it("renders godmode routes for godmode users", () => {
    state.isGodmode = true

    render(<GodmodeLayout />)

    expect(screen.getByText("Protected page")).not.toBeNull()
  })
})
