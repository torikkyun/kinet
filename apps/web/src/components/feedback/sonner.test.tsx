import { cleanup, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

const mocks = vi.hoisted(() => ({
  useIsMobile: vi.fn(),
}))

vi.mock("@/hooks/use-mobile", () => ({
  useIsMobile: mocks.useIsMobile,
}))

vi.mock("@/hooks/use-theme-preference", () => ({
  useThemePreference: () => ({ preference: "light" }),
}))

vi.mock("sonner", () => ({
  Toaster: ({ position }: { position: string }) => (
    <div data-testid="sonner" data-position={position} />
  ),
}))

import { Toaster } from "./sonner"

afterEach(cleanup)

describe("Toaster", () => {
  it("uses the position reported by useIsMobile", () => {
    mocks.useIsMobile.mockReturnValue(false)
    const { rerender } = render(<Toaster />)

    expect(screen.getByTestId("sonner").getAttribute("data-position")).toBe(
      "bottom-left",
    )

    mocks.useIsMobile.mockReturnValue(true)
    rerender(<Toaster />)

    expect(screen.getByTestId("sonner").getAttribute("data-position")).toBe(
      "top-left",
    )
  })
})
