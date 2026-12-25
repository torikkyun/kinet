import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { toast } from "sonner"

import type { GodUser } from "@/api/endpoints/users"
import { GodUsersPage } from "@/features/godmode/god-users-page"
import { i18n } from "@/lib/i18n"

vi.mock("sonner", () => ({
  toast: { success: vi.fn() },
}))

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

function userRow(name: string) {
  const row = screen.getAllByRole("row").find((item) => item.textContent?.includes(name))
  if (!row) throw new Error(`Could not find user row for ${name}`)
  return within(row)
}

async function selectUserAction(name: string, action: string) {
  fireEvent.click(userRow(name).getByRole("button", { name: `Actions for ${name}` }))
  fireEvent.click(await screen.findByRole("menuitem", { name: action }))
}

afterEach(() => {
  cleanup()
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
  vi.mocked(toast.success).mockReset()
})

beforeEach(() => {
  i18n.changeLanguage("en")
  vi.stubEnv("VITE_API_URL", "")
})

describe("GodUsersPage mobile cards (review 9)", () => {
  it("leaves the default active status and human kind off the card", async () => {
    i18n.changeLanguage("en")
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url === "/api/v1/users?limit=50") {
        return jsonResponse({ items: [user({ id: TARGET_ID, status: "active", kind: "human" })], next_cursor: null })
      }
      return jsonResponse({ error: { code: "NOT_FOUND" } }, 404)
    }))
    const { container } = renderPage()
    await waitFor(() => expect(container.querySelector("article")).not.toBeNull())
    const card = container.querySelector("article") as HTMLElement

    expect(card.textContent).not.toContain(i18n.t("audit.userStatuses.active"))
    expect(card.textContent).not.toContain(i18n.t("godUsers.kinds.human"))
  })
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

    await screen.findByRole("row", { name: /Sam User/ })
    expect(screen.getByRole("table")).not.toBeNull()
    expect(userRow("Sam User").getByText("Invited")).not.toBeNull()
    expect(userRow("Sam User").getByText("Agent")).not.toBeNull()
    const menuTrigger = userRow("Godmode Admin").getByRole("button", {
      name: "Actions for Godmode Admin",
    })
    fireEvent.click(menuTrigger)
    const disableAction = await screen.findByRole("menuitem", { name: "Disable" })
    const revokeAction = screen.getByRole("menuitem", { name: "Revoke godmode" })
    expect(disableAction.getAttribute("aria-disabled")).toBe("true")
    expect(revokeAction.getAttribute("aria-disabled")).toBe("true")
    expect(disableAction.getAttribute("aria-describedby")).toBe(
      "god-user-self-actions-reason-" + SELF_ID + "-table",
    )
    fireEvent.click(screen.getByRole("menuitem", { name: "Change email" }))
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
    expect(document.activeElement).toBe(menuTrigger)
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
    await screen.findByRole("row", { name: /Sam User/ })
    await selectUserAction("Sam User", "Disable")
    expect(await screen.findByText(
      "All of this account's sessions will end, and activation and password-reset links will stop working.",
    )).not.toBeNull()
    fireEvent.click(screen.getByRole("button", { name: /^Disable$/ }))

    await waitFor(() => {
      expect(userRow("Sam User").getByText("Disabled")).not.toBeNull()
    })
    expect(patchBody).toEqual({ disabled: true })
  })

  it.each([
    {
      action: "Disable",
      code: "NOT_FOUND",
      status: 404,
      patch: { disabled: true },
      fieldError: false,
    },
    {
      action: "Revoke godmode",
      code: "LAST_GODMODE",
      status: 409,
      patch: { is_godmode: false },
      fieldError: false,
      godmode: true,
    },
    {
      action: "Change email",
      code: "EMAIL_TAKEN",
      status: 409,
      patch: { email: "duplicate@example.test" },
      fieldError: true,
    },
    {
      action: "Change email",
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
    await screen.findByRole("row", { name: /Sam User/ })
    await selectUserAction("Sam User", scenario.action)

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
      const email = screen.getByLabelText("Email")
      expect(email.getAttribute("aria-invalid")).toBe("true")
      expect(email.getAttribute("aria-describedby")).toBe("god-user-email-error")
      expect(document.getElementById("god-user-email-error")?.textContent).toBe(
        i18n.t(`errors.${scenario.code}`),
      )
    } else {
      expect(await screen.findByText(i18n.t(`errors.${scenario.code}`))).not.toBeNull()
    }
  })

  it("reloads the user list after a NOT_FOUND save and keeps the error in the dialog", async () => {
    let listed = [user()]
    let listCalls = 0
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
        listCalls += 1
        return jsonResponse({ items: listed, next_cursor: null })
      }
      if (url === `/api/v1/users/${TARGET_ID}` && init?.method === "PATCH") {
        listed = []
        return jsonResponse({ error: { code: "NOT_FOUND", params: null } }, 404)
      }
      throw new Error(`Unexpected request: ${init?.method ?? "GET"} ${url}`)
    })
    vi.stubGlobal("fetch", fetchMock)

    renderPage()
    await screen.findByRole("row", { name: /Sam User/ })
    await selectUserAction("Sam User", "Disable")
    fireEvent.click(screen.getByRole("button", { name: /^Disable$/ }))

    expect(await screen.findByText(i18n.t("errors.NOT_FOUND"))).not.toBeNull()
    await waitFor(() => {
      expect(listCalls).toBe(2)
    })
    await waitFor(() => {
      expect(screen.queryByRole("row", { name: /Sam User/ })).toBeNull()
    })
    expect(screen.getByText(i18n.t("errors.NOT_FOUND"))).not.toBeNull()
  })

  it("explains how to re-invite an enabled account returned to invited status", async () => {
    let target = user({ name: "No Password User", status: "disabled" })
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
        target = { ...target, status: "invited" }
        return jsonResponse(target)
      }
      throw new Error(`Unexpected request: ${init?.method ?? "GET"} ${url}`)
    })
    vi.stubGlobal("fetch", fetchMock)

    renderPage()
    await screen.findByRole("row", { name: /No Password User/ })
    await selectUserAction("No Password User", "Enable")
    fireEvent.click(screen.getByRole("button", { name: /^Enable$/ }))

    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(
        i18n.t("godUsers.toast.enabledInvited", { name: "No Password User" }),
      )
    })
  })
})
