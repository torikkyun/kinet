import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import type { GodUser } from "@/api/endpoints/users"
import { GodUsersPage } from "@/features/godmode/god-users-page"
import { i18n } from "@/lib/i18n"

const NOW = "2026-12-20T03:00:00Z"
const SELF_ID = "00000000-0000-4000-8000-000000000001"
const TARGET_ID = "00000000-0000-4000-8000-000000000002"

function user(overrides: Partial<GodUser> = {}): GodUser {
  return {
    created_at: NOW,
    email: "sam@example.test",
    id: TARGET_ID,
    is_godmode: false,
    kind: "human",
    locale: "en",
    name: "Sam User",
    status: "active",
    updated_at: NOW,
    ...overrides,
  }
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  })
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <GodUsersPage />
    </QueryClientProvider>,
  )
}

afterEach(() => {
  cleanup()
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

beforeEach(() => {
  i18n.changeLanguage("en")
  vi.stubEnv("VITE_API_URL", "")
})

describe("GodUsersPage", () => {
  it("shows user status and kind, disables self-protection actions, and refreshes /me after self email changes", async () => {
    const self = user({
      id: SELF_ID,
      email: "admin@example.test",
      is_godmode: true,
      name: "Godmode Admin",
    })
    const target = user({ kind: "agent", status: "invited" })
    let currentEmail = self.email
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url === "/api/v1/me") {
        return jsonResponse({
          id: SELF_ID,
          email: currentEmail,
          name: self.name,
          locale: "en",
          kind: "human",
          status: "active",
          is_godmode: true,
        })
      }
      if (url === "/api/v1/users?limit=50") {
        return jsonResponse({ items: [self, target], next_cursor: null })
      }
      if (init?.method === "PATCH") {
        const patch = JSON.parse(String(init.body)) as { email: string }
        currentEmail = patch.email
        return jsonResponse({ ...self, email: currentEmail })
      }
      throw new Error(`Unexpected request: ${init?.method ?? "GET"} ${url}`)
    })
    vi.stubGlobal("fetch", fetchMock)

    renderPage()

    await screen.findByText("Sam User")
    expect(screen.getByText("Invited")).not.toBeNull()
    expect(screen.getByText("Agent")).not.toBeNull()
    expect(screen.getByRole("button", { name: "Disable: Godmode Admin" }).hasAttribute("disabled"))
      .toBe(true)
    expect(screen.getByRole("button", { name: "Revoke godmode: Godmode Admin" }).hasAttribute("disabled"))
      .toBe(true)
    expect(
      screen.getByRole("button", { name: "Disable: Godmode Admin" }).getAttribute("aria-describedby"),
    ).toBe("god-user-self-actions-reason")

    fireEvent.click(screen.getByRole("button", { name: "Change email: Godmode Admin" }))
    expect(await screen.findByText(
      "Changing the email invalidates the account's existing activation and password-reset links.",
    )).not.toBeNull()
    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "admin+updated@example.test" },
    })
    fireEvent.click(screen.getByRole("button", { name: /^Change email$/ }))

    await waitFor(() => {
      expect(currentEmail).toBe("admin+updated@example.test")
    })
    await waitFor(() => {
      expect(fetchMock.mock.calls.filter(([url]) => String(url) === "/api/v1/me").length).toBe(2)
    })
  })

  it("confirms disabling and sends a single disabled field", async () => {
    let target = user()
    let patchBody: unknown
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url === "/api/v1/me") {
        return jsonResponse({
          id: SELF_ID,
          email: "admin@example.test",
          name: "Godmode Admin",
          locale: "en",
          kind: "human",
          status: "active",
          is_godmode: true,
        })
      }
      if (url === "/api/v1/users?limit=50") {
        return jsonResponse({ items: [target], next_cursor: null })
      }
      if (url === `/api/v1/users/${TARGET_ID}` && init?.method === "PATCH") {
        patchBody = JSON.parse(String(init.body))
        target = { ...target, status: "disabled" }
        return jsonResponse(target)
      }
      throw new Error(`Unexpected request: ${init?.method ?? "GET"} ${url}`)
    })
    vi.stubGlobal("fetch", fetchMock)

    renderPage()
    await screen.findByText("Sam User")
    fireEvent.click(screen.getByRole("button", { name: "Disable: Sam User" }))
    expect(await screen.findByText(
      "All of this account's sessions will end, and activation and password-reset links will stop working.",
    )).not.toBeNull()
    fireEvent.click(screen.getByRole("button", { name: /^Disable$/ }))

    await screen.findByText("Disabled")
    expect(patchBody).toEqual({ disabled: true })
  })

  it.each([
    {
      action: "Disable",
      button: "Disable: Sam User",
      code: "NOT_FOUND",
      status: 404,
      patch: { disabled: true },
      fieldError: false,
    },
    {
      action: "Revoke godmode",
      button: "Revoke godmode: Sam User",
      code: "LAST_GODMODE",
      status: 409,
      patch: { is_godmode: false },
      fieldError: false,
      godmode: true,
    },
    {
      action: "Change email",
      button: "Change email: Sam User",
      code: "EMAIL_TAKEN",
      status: 409,
      patch: { email: "duplicate@example.test" },
      fieldError: true,
    },
    {
      action: "Change email",
      button: "Change email: Sam User",
      code: "VALIDATION_FAILED",
      status: 422,
      patch: { email: "person@localhost" },
      fieldError: true,
      params: { errors: [{ loc: ["body", "email"], type: "value_error" }] },
    },
  ])("shows $code in the action dialog", async (scenario) => {
    const target = user({ is_godmode: scenario.godmode ?? false })
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url === "/api/v1/me") {
        return jsonResponse({
          id: SELF_ID,
          email: "admin@example.test",
          name: "Godmode Admin",
          locale: "en",
          kind: "human",
          status: "active",
          is_godmode: true,
        })
      }
      if (url === "/api/v1/users?limit=50") {
        return jsonResponse({ items: [target], next_cursor: null })
      }
      if (url === `/api/v1/users/${TARGET_ID}` && init?.method === "PATCH") {
        return jsonResponse(
          { error: { code: scenario.code, params: scenario.params ?? null } },
          scenario.status,
        )
      }
      throw new Error(`Unexpected request: ${init?.method ?? "GET"} ${url}`)
    })
    vi.stubGlobal("fetch", fetchMock)

    renderPage()
    await screen.findByText("Sam User")
    fireEvent.click(screen.getByRole("button", { name: scenario.button }))

    if ("email" in scenario.patch) {
      fireEvent.change(await screen.findByLabelText("Email"), {
        target: { value: scenario.patch.email },
      })
      if (scenario.code === "VALIDATION_FAILED") {
        fireEvent.submit(screen.getByLabelText("Email").closest("form")!)
      } else {
        fireEvent.click(
          screen.getByRole("button", { name: new RegExp(`^${scenario.action}$`) }),
        )
      }
    } else {
      fireEvent.click(
        screen.getByRole("button", { name: new RegExp(`^${scenario.action}$`) }),
      )
    }

    if (scenario.fieldError) {
      expect(await screen.findByText(i18n.t(`errors.${scenario.code}`))).not.toBeNull()
      expect(screen.getByLabelText("Email").getAttribute("aria-invalid")).toBe("true")
    } else {
      expect(await screen.findByText(i18n.t(`errors.${scenario.code}`))).not.toBeNull()
    }
  })
})
