import { cleanup, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/account/hooks/use-change-password", () => ({
  useChangePassword: () => ({
    error: null,
    isError: false,
    isPending: false,
    isSuccess: false,
    mutateAsync: vi.fn(),
    reset: vi.fn(),
  }),
}))

import { PasswordForm } from "@/features/account/components/password-form"

afterEach(cleanup)

describe("PasswordForm username field (L6)", () => {
  it("provides an autofillable username field without layout impact or keyboard focus", () => {
    render(<PasswordForm email="member@example.com" />)

    const username = screen.getByDisplayValue<HTMLInputElement>("member@example.com")

    expect(username.type).toBe("text")
    expect(username.classList.contains("sr-only")).toBe(true)
    expect(username.classList.contains("w-full")).toBe(false)
    expect(username.tabIndex).toBe(-1)
    expect(username.autocomplete).toBe("username")
    expect(username.getAttribute("aria-hidden")).toBe("true")
  })
})
