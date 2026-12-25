import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import type { ReactNode } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { toast } from "sonner"

import type {
  FailedEmail,
  SmtpSettings,
  SmtpSettingsUpdate,
  SmtpTestRequest,
} from "@/api/endpoints/instance"
import { GodEmailPage } from "@/features/godmode/god-email-page"
import { formatDateTime } from "@/lib/format-date"
import { i18n } from "@/lib/i18n"

vi.mock("sonner", () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}))

vi.mock("@tanstack/react-router", () => ({
  Link: ({ children, to }: { children: ReactNode; to: string }) => (
    <a href={to}>{children}</a>
  ),
  useBlocker: () => ({ status: "idle" }),
}))

// Mirrors DEFAULT_EMAIL_TEMPLATES in apps/api/src/modules/instance/email.py.
const EMAIL_TEMPLATES = [
  {
    key: "invite",
    locale: "vi",
    subject: "Mời bạn tham gia {{workspace_name}}",
    body: "<p>Xin chào,</p>",
    updated_at: "2026-12-20T03:00:00.000Z",
  },
  {
    key: "invite",
    locale: "en",
    subject: "You are invited to {{workspace_name}}",
    body: "<p>Hi,</p>",
    updated_at: "2026-12-20T03:00:00.000Z",
  },
  {
    key: "password_reset",
    locale: "vi",
    subject: "Đặt lại mật khẩu Kinet",
    body: "<p>Xin chào {{user_name}},</p>",
    updated_at: "2026-12-20T03:00:00.000Z",
  },
  {
    key: "password_reset",
    locale: "en",
    subject: "Reset your Kinet password",
    body: "<p>Hi {{user_name}},</p>",
    updated_at: "2026-12-20T03:00:00.000Z",
  },
]

const CONFIGURED: SmtpSettings = {
  host: "smtp.example.test",
  port: 587,
  username: "mailer",
  from_address: "no-reply@example.test",
  from_name: "Kinet",
  use_tls: true,
  has_password: true,
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  })
}

function apiErrorResponse(code: string, status: number, params: unknown = null) {
  return jsonResponse(
    {
      error: {
        code,
        params,
        request_id: "00000000-0000-4000-8000-000000000099",
      },
    },
    status,
  )
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const result = render(
    <QueryClientProvider client={queryClient}>
      <GodEmailPage />
    </QueryClientProvider>,
  )
  return { ...result, queryClient }
}

let saved: SmtpSettings | null = null
let putBodies: SmtpSettingsUpdate[] = []
let testBodies: SmtpTestRequest[] = []
let putHandler: (body: SmtpSettingsUpdate) => Response | Promise<Response>
let testHandler: (body: SmtpTestRequest) => Response | Promise<Response>
let failedEmails: FailedEmail[] = []
let failedListRequests: string[] = []
let failedListHandler: ((url: URL) => Response | Promise<Response>) | null = null
let retryRequests: Array<{ path: string; method: string }> = []
let retryHandler: (id: string) => Response | Promise<Response>

function failedEmail(id: number, overrides: Partial<FailedEmail> = {}): FailedEmail {
  return {
    id: `00000000-0000-4000-8000-${String(id).padStart(12, "0")}`,
    kind: "invite",
    to_email: "member@example.test",
    attempts: 3,
    status: "failed",
    last_error: "550 5.1.1 mailbox unavailable",
    next_attempt_at: null,
    created_at: "2026-12-20T03:00:00.000Z",
    ...overrides,
  }
}

// Mirrors apps/api/src/modules/instance/service.py: retry_failed_email.
function applyRetry(id: string): Response {
  const current = failedEmails.find((item) => item.id === id)
  if (!current) return apiErrorResponse("NOT_FOUND", 404)
  if (current.status === "done" || (current.status === "pending" && current.attempts === 0)) {
    return apiErrorResponse("CONFLICT", 409)
  }
  const queued: FailedEmail = {
    ...current,
    status: "pending",
    attempts: 0,
    last_error: null,
    next_attempt_at: "2026-12-20T03:05:00.000Z",
  }
  // list_failed_emails only returns failed rows and pending rows with attempts > 0.
  failedEmails = failedEmails.filter((item) => item.id !== id)
  return jsonResponse(queued, 202)
}

function formatExpectedDateTime(value: string) {
  return formatDateTime(value, i18n.language) ?? ""
}

function applyPut(body: SmtpSettingsUpdate): Response {
  // Mirrors the API: a stored password must be sent again when host, port or TLS changes.
  const needsPassword =
    saved?.has_password === true &&
    !("password" in body) &&
    (saved.host !== body.host ||
      saved.port !== body.port ||
      (saved.use_tls && !body.use_tls))
  if (needsPassword) {
    return apiErrorResponse("VALIDATION_FAILED", 422, {
      errors: [{ loc: ["body", "password"], type: "password_required" }],
    })
  }
  let hasPassword = saved?.has_password ?? false
  if ("password" in body) {
    // On the API an explicit null clears the password and a truthy string
    // replaces it, while "" leaves the stored password untouched.
    if (body.password === null) hasPassword = false
    else if (body.password) hasPassword = true
  }
  const next: SmtpSettings = {
    host: body.host,
    port: body.port,
    username: body.username ?? null,
    from_address: body.from_address,
    from_name: body.from_name,
    use_tls: body.use_tls,
    has_password: hasPassword,
  }
  saved = next
  return jsonResponse(next)
}

function installFetch() {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const parsed = new URL(url, "http://localhost")
    if (url === "/api/v1/instance/smtp" && init?.method === "PUT") {
      const body = JSON.parse(String(init.body)) as SmtpSettingsUpdate
      putBodies.push(body)
      return putHandler(body)
    }
    if (url === "/api/v1/instance/smtp") {
      return jsonResponse(saved)
    }
    if (url === "/api/v1/instance/smtp/test" && init?.method === "POST") {
      const body = JSON.parse(String(init.body)) as SmtpTestRequest
      testBodies.push(body)
      return testHandler(body)
    }
    if (parsed.pathname === "/api/v1/instance/failed-emails") {
      failedListRequests.push(parsed.search)
      if (failedListHandler) return failedListHandler(parsed)
      return jsonResponse({ items: failedEmails, next_cursor: null })
    }
    if (
      parsed.pathname === "/api/v1/instance/email-templates" &&
      (init?.method ?? "GET") === "GET"
    ) {
      return jsonResponse({ items: EMAIL_TEMPLATES, next_cursor: null })
    }
    const retryMatch = parsed.pathname.match(
      /^\/api\/v1\/instance\/failed-emails\/([^/]+)\/retry$/,
    )
    if (retryMatch && init?.method === "POST") {
      const id = decodeURIComponent(retryMatch[1] as string)
      retryRequests.push({ path: parsed.pathname, method: init.method })
      return retryHandler(id)
    }
    throw new Error(`Unexpected request: ${init?.method ?? "GET"} ${url}`)
  })
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

function fieldFor(input: HTMLElement) {
  const field = input.closest('[data-slot="field"]')
  if (!field) throw new Error("Input is not inside a Field")
  return field as HTMLElement
}

async function waitForForm() {
  return (await screen.findByLabelText("Host")) as HTMLInputElement
}

beforeEach(() => {
  i18n.changeLanguage("en")
  vi.stubEnv("VITE_API_URL", "")
  saved = null
  putBodies = []
  testBodies = []
  putHandler = applyPut
  testHandler = () => new Response(null, { status: 204 })
  failedEmails = []
  failedListRequests = []
  failedListHandler = null
  retryRequests = []
  retryHandler = applyRetry
})

afterEach(() => {
  cleanup()
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
  vi.mocked(toast.success).mockReset()
  vi.mocked(toast.error).mockReset()
})

describe("GodEmailPage loading (review 3)", () => {
  it("shows one loading block per card while settings and failed emails load", () => {
    vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => {})))
    const { container } = renderPage()

    expect(container.querySelectorAll('[data-slot="skeleton"]')).toHaveLength(3)
  })
})

describe("GodEmailPage SMTP section", () => {
  it("shows a skeleton while settings load", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise<Response>(() => {})),
    )

    const { container } = renderPage()

    expect(container.querySelector('[data-slot="skeleton"]')).not.toBeNull()
    expect(screen.queryByLabelText("Host")).toBeNull()
  })

  it("shows an empty form with port 587 and the not-configured notice", async () => {
    installFetch()

    renderPage()
    const host = await waitForForm()

    expect(host.value).toBe("")
    expect((screen.getByLabelText("Port") as HTMLInputElement).value).toBe("587")
    expect((screen.getByLabelText("Username") as HTMLInputElement).value).toBe("")
    expect((screen.getByLabelText("From address") as HTMLInputElement).value).toBe("")
    expect((screen.getByLabelText("From name") as HTMLInputElement).value).toBe("")
    expect(screen.getByText(i18n.t("godEmail.smtp.notConfigured"))).not.toBeNull()
    expect(screen.queryByRole("button", { name: "Remove password" })).toBeNull()
    expect(screen.getByRole("switch").getAttribute("aria-checked")).toBe("true")
  })

  it("shows saved settings, keeps the password blank, and marks a saved password", async () => {
    saved = { ...CONFIGURED }
    installFetch()

    renderPage()
    const host = await waitForForm()
    const password = screen.getByLabelText("Password") as HTMLInputElement

    expect(host.value).toBe("smtp.example.test")
    expect((screen.getByLabelText("Port") as HTMLInputElement).value).toBe("587")
    expect((screen.getByLabelText("Username") as HTMLInputElement).value).toBe("mailer")
    expect((screen.getByLabelText("From address") as HTMLInputElement).value).toBe(
      "no-reply@example.test",
    )
    expect((screen.getByLabelText("From name") as HTMLInputElement).value).toBe("Kinet")
    expect(password.value).toBe("")
    expect(password.type).toBe("password")
    expect(password.getAttribute("autocomplete")).toBe("new-password")
    expect(password.placeholder).toBe(i18n.t("godEmail.smtp.passwordKeepPlaceholder"))
    expect(screen.queryByText(i18n.t("godEmail.smtp.passwordEmpty"))).toBeNull()
    expect(screen.getByRole("button", { name: "Remove password" })).not.toBeNull()
    expect((screen.getByRole("button", { name: "Save changes" }) as HTMLButtonElement).disabled).toBe(
      true,
    )
  })

  it("keeps the password key out of the PUT body when the password field is empty", async () => {
    saved = { ...CONFIGURED }
    installFetch()

    renderPage()
    await waitForForm()
    fireEvent.change(screen.getByLabelText("From name"), { target: { value: "Kinet Support" } })
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }))

    await waitFor(() => {
      expect(putBodies).toHaveLength(1)
    })
    const body = putBodies[0] as unknown as Record<string, unknown>
    expect("password" in body).toBe(false)
    expect(body).toEqual({
      host: "smtp.example.test",
      port: 587,
      username: "mailer",
      from_address: "no-reply@example.test",
      from_name: "Kinet Support",
      use_tls: true,
    })
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(i18n.t("godEmail.smtp.saved"))
    })
    expect(saved?.has_password).toBe(true)
    expect((screen.getByLabelText("Password") as HTMLInputElement).value).toBe("")
  })

  it("sends the new password in the PUT body when one is typed", async () => {
    saved = { ...CONFIGURED }
    installFetch()

    renderPage()
    await waitForForm()
    fireEvent.input(screen.getByLabelText("Password"), {
      target: { value: "new-secret" },
    })
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }))

    await waitFor(() => {
      expect(putBodies).toHaveLength(1)
    })
    expect(putBodies[0]?.password).toBe("new-secret")
    await waitFor(() => {
      expect((screen.getByLabelText("Password") as HTMLInputElement).value).toBe("")
    })
  })

  it("drops the saved password from the mutation cache after saving", async () => {
    saved = { ...CONFIGURED }
    installFetch()
    const { queryClient } = renderPage()

    await waitForForm()
    fireEvent.input(screen.getByLabelText("Password"), {
      target: { value: "new-secret" },
    })
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }))

    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(i18n.t("godEmail.smtp.saved"))
    })
    await waitFor(() => {
      expect(queryClient.getMutationCache().getAll()).toHaveLength(0)
    })
  })

  it("sends password: null after the remove-password confirmation", async () => {
    saved = { ...CONFIGURED }
    installFetch()

    renderPage()
    await waitForForm()
    fireEvent.click(screen.getByRole("button", { name: "Remove password" }))
    expect(await screen.findByText(i18n.t("godEmail.smtp.removePasswordTitle"))).not.toBeNull()
    expect(putBodies).toHaveLength(0)

    fireEvent.click(screen.getByRole("button", { name: "Remove" }))

    await waitFor(() => {
      expect(putBodies).toHaveLength(1)
    })
    expect(putBodies[0]).toHaveProperty("password", null)
    expect(putBodies[0]).toMatchObject({
      host: "smtp.example.test",
      port: 587,
      username: "mailer",
      from_address: "no-reply@example.test",
      from_name: "Kinet",
      use_tls: true,
    })
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(i18n.t("godEmail.smtp.passwordRemoved"))
    })
    expect(screen.queryByRole("button", { name: "Remove password" })).toBeNull()
    expect(screen.getByText(i18n.t("godEmail.smtp.passwordEmpty"))).not.toBeNull()
  })

  it("removes the password from the saved settings and keeps unsaved host edits", async () => {
    saved = { ...CONFIGURED }
    installFetch()

    renderPage()
    const host = await waitForForm()
    fireEvent.change(host, { target: { value: "draft.example.test" } })
    fireEvent.click(screen.getByRole("button", { name: "Remove password" }))
    fireEvent.click(await screen.findByRole("button", { name: "Remove" }))

    await waitFor(() => {
      expect(putBodies).toHaveLength(1)
    })
    expect(putBodies[0]).toEqual({
      host: "smtp.example.test",
      port: 587,
      username: "mailer",
      from_address: "no-reply@example.test",
      from_name: "Kinet",
      use_tls: true,
      password: null,
    })
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(i18n.t("godEmail.smtp.passwordRemoved"))
    })
    expect(saved?.host).toBe("smtp.example.test")
    expect(saved?.has_password).toBe(false)
    expect(host.value).toBe("draft.example.test")
    expect(screen.getByText(i18n.t("godEmail.smtp.test.unsaved"))).not.toBeNull()
    expect(
      (screen.getByRole("button", { name: "Save changes" }) as HTMLButtonElement).disabled,
    ).toBe(false)
  })

  it("removes the saved password even when the draft form has an invalid field", async () => {
    saved = { ...CONFIGURED }
    installFetch()

    renderPage()
    const host = await waitForForm()
    fireEvent.change(host, { target: { value: "" } })
    fireEvent.click(screen.getByRole("button", { name: "Remove password" }))
    fireEvent.click(await screen.findByRole("button", { name: "Remove" }))

    await waitFor(() => {
      expect(putBodies).toHaveLength(1)
    })
    expect(putBodies[0]).toMatchObject({
      host: "smtp.example.test",
      password: null,
    })
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(i18n.t("godEmail.smtp.passwordRemoved"))
    })
    expect(saved?.host).toBe("smtp.example.test")
    expect(saved?.has_password).toBe(false)
    expect(host.value).toBe("")
  })

  it("asks for the password again when the host changes and saves once it is typed", async () => {
    saved = { ...CONFIGURED }
    installFetch()

    renderPage()
    const host = await waitForForm()
    const password = screen.getByLabelText("Password") as HTMLInputElement
    fireEvent.change(host, { target: { value: "smtp2.example.test" } })
    expect(screen.getByText(i18n.t("godEmail.smtp.passwordReenter"))).not.toBeNull()

    fireEvent.click(screen.getByRole("button", { name: "Save changes" }))
    expect(await screen.findByText(i18n.t("godEmail.smtp.passwordReenter"))).not.toBeNull()
    expect(password.getAttribute("aria-invalid")).toBe("true")
    expect(fieldFor(password).getAttribute("data-invalid")).toBe("true")
    expect(within(fieldFor(password)).queryByText(i18n.t("errors.VALIDATION_FAILED"))).toBeNull()
    expect(screen.queryByText(i18n.t("errors.VALIDATION_FAILED"))).toBeNull()
    expect(screen.getAllByText(i18n.t("godEmail.smtp.passwordReenter"))).toHaveLength(1)

    fireEvent.input(password, { target: { value: "new-secret" } })
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }))
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(i18n.t("godEmail.smtp.saved"))
    })
    expect(putBodies[1]?.password).toBe("new-secret")
  })

  it("does not ask for the password when only the from name changes", async () => {
    saved = { ...CONFIGURED }
    installFetch()

    renderPage()
    await waitForForm()
    fireEvent.change(screen.getByLabelText("From name"), { target: { value: "Kinet Support" } })

    expect(screen.queryByText(i18n.t("godEmail.smtp.passwordReenter"))).toBeNull()
  })

  it("asks for the password again when TLS is turned off", async () => {
    saved = { ...CONFIGURED }
    installFetch()

    renderPage()
    await waitForForm()
    fireEvent.click(screen.getByRole("switch"))

    expect(screen.getByText(i18n.t("godEmail.smtp.passwordReenter"))).not.toBeNull()
  })

  it("does not ask for the password when no password is saved", async () => {
    saved = { ...CONFIGURED, has_password: false }
    installFetch()

    renderPage()
    const host = await waitForForm()
    fireEvent.change(host, { target: { value: "smtp2.example.test" } })

    expect(screen.queryByText(i18n.t("godEmail.smtp.passwordReenter"))).toBeNull()
  })

  it("shows the SMTP error message from params.message below the test button", async () => {
    saved = { ...CONFIGURED }
    testHandler = () =>
      apiErrorResponse("SMTP_SEND_FAILED", 502, {
        message: "Connection refused by smtp.example.test:587",
      })
    installFetch()

    renderPage()
    await waitForForm()
    fireEvent.click(screen.getByRole("button", { name: "Send test" }))

    expect(
      await screen.findByText("Connection refused by smtp.example.test:587"),
    ).not.toBeNull()
    expect(testBodies).toEqual([{ to: null }])
    expect(toast.success).not.toHaveBeenCalled()
  })

  it("shows VALIDATION_FAILED at the field named by loc", async () => {
    saved = { ...CONFIGURED }
    putHandler = () =>
      apiErrorResponse("VALIDATION_FAILED", 422, {
        errors: [{ loc: ["body", "from_name"], type: "value_error" }],
      })
    installFetch()

    renderPage()
    await waitForForm()
    const fromName = screen.getByLabelText("From name") as HTMLInputElement
    const host = screen.getByLabelText("Host") as HTMLInputElement
    fireEvent.change(fromName, { target: { value: "Kinet Support" } })
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }))

    expect(await screen.findByText(i18n.t("errors.VALIDATION_FAILED"))).not.toBeNull()
    expect(fromName.getAttribute("aria-invalid")).toBe("true")
    expect(fieldFor(fromName).getAttribute("data-invalid")).toBe("true")
    expect(within(fieldFor(fromName)).getByText(i18n.t("errors.VALIDATION_FAILED"))).not.toBeNull()
    expect(fromName.getAttribute("aria-describedby")).toBe("smtp-from-name-error")
    expect(document.getElementById("smtp-from-name-error")?.textContent).toBe(
      i18n.t("errors.VALIDATION_FAILED"),
    )
    expect(host.getAttribute("aria-invalid")).toBeNull()
    expect(host.getAttribute("aria-describedby")).toBeNull()
    expect(fieldFor(host).getAttribute("data-invalid")).toBeNull()
    expect(screen.queryByText(i18n.t("auth.errorTitle"))).toBeNull()
  })

  it("sends only one PUT when save is clicked twice", async () => {
    saved = { ...CONFIGURED }
    let release: () => void = () => {}
    putHandler = async (body) => {
      await new Promise<void>((resolve) => {
        release = resolve
      })
      return applyPut(body)
    }
    installFetch()

    renderPage()
    await waitForForm()
    fireEvent.change(screen.getByLabelText("From name"), { target: { value: "Kinet Support" } })
    const save = screen.getByRole("button", { name: "Save changes" })
    fireEvent.click(save)
    fireEvent.click(save)

    await waitFor(() => {
      expect(putBodies).toHaveLength(1)
    })
    expect(save).toHaveProperty("disabled", true)
    release()
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(i18n.t("godEmail.smtp.saved"))
    })
    expect(putBodies).toHaveLength(1)
  })

  it("sends the test to the from address when the recipient is blank", async () => {
    saved = { ...CONFIGURED }
    installFetch()

    renderPage()
    await waitForForm()
    fireEvent.click(screen.getByRole("button", { name: "Send test" }))

    await waitFor(() => {
      expect(testBodies).toEqual([{ to: null }])
    })
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(i18n.t("godEmail.smtp.test.sent"))
    })
  })

  it("sends the typed test recipient", async () => {
    saved = { ...CONFIGURED }
    installFetch()

    renderPage()
    await waitForForm()
    fireEvent.change(screen.getByLabelText("Recipient"), {
      target: { value: "ops@example.test" },
    })
    fireEvent.click(screen.getByRole("button", { name: "Send test" }))

    await waitFor(() => {
      expect(testBodies).toEqual([{ to: "ops@example.test" }])
    })
  })

  it("sends only one test request when the button is clicked twice", async () => {
    saved = { ...CONFIGURED }
    let release: () => void = () => {}
    testHandler = async () => {
      await new Promise<void>((resolve) => {
        release = resolve
      })
      return new Response(null, { status: 204 })
    }
    installFetch()

    renderPage()
    await waitForForm()
    const send = screen.getByRole("button", { name: "Send test" })
    fireEvent.click(send)
    fireEvent.click(send)

    await waitFor(() => {
      expect(testBodies).toHaveLength(1)
    })
    expect((send as HTMLButtonElement).disabled).toBe(true)
    release()
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(i18n.t("godEmail.smtp.test.sent"))
    })
    expect(testBodies).toHaveLength(1)
  })

  it("asks to save SMTP settings when the test returns SMTP_NOT_CONFIGURED", async () => {
    testHandler = () => apiErrorResponse("SMTP_NOT_CONFIGURED", 409)
    installFetch()

    renderPage()
    await waitForForm()
    fireEvent.click(screen.getByRole("button", { name: "Send test" }))

    expect(
      await screen.findByText(i18n.t("godEmail.smtp.test.notConfigured")),
    ).not.toBeNull()
  })

  it("warns that the test uses the saved settings when the form has unsaved changes", async () => {
    saved = { ...CONFIGURED }
    installFetch()

    renderPage()
    const host = await waitForForm()
    expect(screen.queryByText(i18n.t("godEmail.smtp.test.unsaved"))).toBeNull()

    fireEvent.change(host, { target: { value: "smtp2.example.test" } })

    expect(screen.getByText(i18n.t("godEmail.smtp.test.unsaved"))).not.toBeNull()
  })

  it("hints implicit TLS on port 465 without changing the TLS switch", async () => {
    saved = { ...CONFIGURED, use_tls: false }
    installFetch()

    renderPage()
    await waitForForm()
    const port = screen.getByLabelText("Port") as HTMLInputElement
    const tls = screen.getByRole("switch")

    expect(screen.getByText(i18n.t("godEmail.smtp.tlsHintOther"))).not.toBeNull()
    expect(tls.getAttribute("aria-checked")).toBe("false")

    fireEvent.change(port, { target: { value: "465" } })

    expect(screen.getByText(i18n.t("godEmail.smtp.tlsHint465"))).not.toBeNull()
    expect(tls.getAttribute("aria-checked")).toBe("false")
  })

  it("shows an error with a retry button instead of a section-level not found", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => apiErrorResponse("NOT_FOUND", 404)),
    )

    renderPage()

    expect(
      (await screen.findAllByText(i18n.t("errors.NOT_FOUND"))).length,
    ).toBeGreaterThan(0)
    expect(
      screen.getAllByRole("button", { name: i18n.t("common.retry") }).length,
    ).toBeGreaterThan(0)
    expect(screen.queryByText(i18n.t("notFound.title"))).toBeNull()
    expect(screen.queryByLabelText("Host")).toBeNull()
  })
})

describe("GodEmailPage failed emails section", () => {
  function failedTable() {
    return within(
      screen.getByRole("region", {
        name: i18n.t("godEmail.failedEmails.tableLabel"),
      }),
    )
  }

  it("shows every column, the readable and raw kinds, and an unknown recipient", async () => {
    const nextAttempt = "2026-12-20T03:10:00.000Z"
    const createdAt = "2026-12-20T02:00:00.000Z"
    failedEmails = [
      failedEmail(1),
      failedEmail(2, {
        kind: "password_reset",
        to_email: null,
        attempts: 1,
        status: "pending",
        last_error: null,
        next_attempt_at: nextAttempt,
        created_at: createdAt,
      }),
      failedEmail(3, {
        kind: "digest_unknown",
        to_email: "other@example.test",
        attempts: 2,
        last_error: "421 try again later",
      }),
    ]
    installFetch()

    renderPage()
    const table = within(
      await screen.findByRole("region", {
        name: i18n.t("godEmail.failedEmails.tableLabel"),
      }),
    )

    for (const column of [
      "kind",
      "recipient",
      "attempts",
      "lastError",
      "status",
      "nextAttempt",
      "createdAt",
      "actions",
    ] as const) {
      expect(
        table.getByRole("columnheader", {
          name: i18n.t(`godEmail.failedEmails.columns.${column}`),
        }),
      ).not.toBeNull()
    }

    const first = failedEmail(1)
    const firstRow = table.getAllByRole("row")[1] as HTMLElement
    expect(within(firstRow).getByText(i18n.t("godEmail.failedEmails.kinds.invite"))).not.toBeNull()
    expect(within(firstRow).getByText("member@example.test")).not.toBeNull()
    expect(within(firstRow).getByText("3")).not.toBeNull()
    expect(within(firstRow).getByText("550 5.1.1 mailbox unavailable")).not.toBeNull()
    expect(within(firstRow).getByText(i18n.t("godEmail.failedEmails.statuses.failed"))).not.toBeNull()
    expect(within(firstRow).getAllByText(i18n.t("godEmail.failedEmails.notAvailable"))).toHaveLength(1)
    expect(
      within(firstRow).getByText(formatExpectedDateTime(first.created_at)),
    ).not.toBeNull()

    const secondRow = table.getAllByRole("row")[2] as HTMLElement
    expect(
      within(secondRow).getByText(i18n.t("godEmail.failedEmails.kinds.password_reset")),
    ).not.toBeNull()
    expect(
      within(secondRow).getByText(i18n.t("godEmail.failedEmails.unknownRecipient")),
    ).not.toBeNull()
    expect(within(secondRow).queryByText("null")).toBeNull()
    expect(within(secondRow).getByText(i18n.t("godEmail.failedEmails.noError"))).not.toBeNull()
    expect(
      within(secondRow).getByText(i18n.t("godEmail.failedEmails.statuses.pending")),
    ).not.toBeNull()
    expect(within(secondRow).getByText(formatExpectedDateTime(nextAttempt))).not.toBeNull()
    expect(within(secondRow).getByText(formatExpectedDateTime(createdAt))).not.toBeNull()

    const thirdRow = table.getAllByRole("row")[3] as HTMLElement
    expect(within(thirdRow).getByText("digest_unknown")).not.toBeNull()
  })

  it("shows the empty state when there are no failed emails", async () => {
    installFetch()

    renderPage()

    expect(
      await screen.findByText(i18n.t("godEmail.failedEmails.emptyTitle")),
    ).not.toBeNull()
    expect(
      screen.getByText(i18n.t("godEmail.failedEmails.emptyDescription")),
    ).not.toBeNull()
    expect(screen.queryByRole("region", {
      name: i18n.t("godEmail.failedEmails.tableLabel"),
    })).toBeNull()
  })

  it("loads more failed emails with the cursor returned by the API", async () => {
    const all = Array.from({ length: 60 }, (_, index) =>
      failedEmail(index + 1, {
        to_email: `user${index + 1}@example.test`,
      }),
    )
    const firstPage = all.slice(0, 50)
    const secondPage = all.slice(50)
    const cursor = firstPage[49]!.id
    failedListHandler = (url) => {
      if (url.searchParams.get("cursor") === cursor) {
        return jsonResponse({ items: secondPage, next_cursor: null })
      }
      if (url.searchParams.get("cursor") === null) {
        return jsonResponse({ items: firstPage, next_cursor: cursor })
      }
      return jsonResponse({ items: [], next_cursor: null })
    }
    installFetch()

    renderPage()
    await waitFor(() => {
      expect(failedTable().getByText("user1@example.test")).not.toBeNull()
    })
    expect(failedTable().queryByText("user60@example.test")).toBeNull()
    expect(failedListRequests).toEqual(["?limit=50"])

    fireEvent.click(
      screen.getByRole("button", { name: i18n.t("godEmail.failedEmails.loadMore") }),
    )

    await waitFor(() => {
      expect(failedTable().getByText("user60@example.test")).not.toBeNull()
    })
    expect(failedListRequests).toEqual([
      "?limit=50",
      `?limit=50&cursor=${cursor}`,
    ])
    expect(
      screen.queryByRole("button", { name: i18n.t("godEmail.failedEmails.loadMore") }),
    ).toBeNull()
  })

  it("retries only the clicked row once, calls the retry URL, and refreshes the list", async () => {
    const target = failedEmail(1, { to_email: "first@example.test" })
    const other = failedEmail(2, { to_email: "second@example.test" })
    failedEmails = [target, other]
    let release: () => void = () => {}
    retryHandler = async (id) => {
      await new Promise<void>((resolve) => {
        release = resolve
      })
      return applyRetry(id)
    }
    installFetch()

    renderPage()
    await waitFor(() => {
      expect(failedTable().getByText("first@example.test")).not.toBeNull()
    })
    const firstButton = failedTable().getByRole("button", {
      name: i18n.t("godEmail.failedEmails.retryFor", {
        recipient: "first@example.test",
      }),
    }) as HTMLButtonElement
    const secondButton = failedTable().getByRole("button", {
      name: i18n.t("godEmail.failedEmails.retryFor", {
        recipient: "second@example.test",
      }),
    }) as HTMLButtonElement

    fireEvent.click(firstButton)
    fireEvent.click(firstButton)

    await waitFor(() => {
      expect(retryRequests).toHaveLength(1)
    })
    expect(firstButton.disabled).toBe(true)
    expect(firstButton.textContent?.trim()).toBe("")
    expect(firstButton.querySelector("svg")?.getAttribute("class")).toContain(
      "animate-spin",
    )
    expect(firstButton.getAttribute("aria-busy")).toBe("true")
    expect(secondButton.disabled).toBe(false)
    expect(retryRequests).toEqual([
      {
        path: `/api/v1/instance/failed-emails/${target.id}/retry`,
        method: "POST",
      },
    ])

    release()
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(
        i18n.t("godEmail.failedEmails.retryQueued"),
      )
    })
    await waitFor(() => {
      expect(failedListRequests).toHaveLength(2)
    })
    await waitFor(() => {
      expect(failedTable().queryByText("first@example.test")).toBeNull()
    })
    expect(failedTable().getByText("second@example.test")).not.toBeNull()
    expect(retryRequests).toHaveLength(1)
    expect(toast.error).not.toHaveBeenCalled()
  })

  it("shows the conflict message and refreshes the list on CONFLICT", async () => {
    failedEmails = [failedEmail(1, { to_email: "gone@example.test" })]
    retryHandler = () => {
      // The API says the email is already done or already queued, so the list drops it.
      failedEmails = []
      return apiErrorResponse("CONFLICT", 409)
    }
    installFetch()

    renderPage()
    await waitFor(() => {
      expect(failedTable().getByText("gone@example.test")).not.toBeNull()
    })
    fireEvent.click(
      failedTable().getByRole("button", {
        name: i18n.t("godEmail.failedEmails.retryFor", {
          recipient: "gone@example.test",
        }),
      }),
    )

    await waitFor(() => {
      expect(toast.error).toHaveBeenCalledWith(i18n.t("godEmail.failedEmails.conflict"))
    })
    expect(toast.success).not.toHaveBeenCalled()
    await waitFor(() => {
      expect(failedListRequests).toHaveLength(2)
    })
    expect(
      await screen.findByText(i18n.t("godEmail.failedEmails.emptyTitle")),
    ).not.toBeNull()
  })

  it("shows the not found message and refreshes the list on NOT_FOUND", async () => {
    failedEmails = [failedEmail(1, { to_email: "missing@example.test" })]
    retryHandler = () => {
      failedEmails = []
      return apiErrorResponse("NOT_FOUND", 404)
    }
    installFetch()

    renderPage()
    await waitFor(() => {
      expect(failedTable().getByText("missing@example.test")).not.toBeNull()
    })
    fireEvent.click(
      failedTable().getByRole("button", {
        name: i18n.t("godEmail.failedEmails.retryFor", {
          recipient: "missing@example.test",
        }),
      }),
    )

    await waitFor(() => {
      expect(toast.error).toHaveBeenCalledWith(i18n.t("godEmail.failedEmails.notFound"))
    })
    await waitFor(() => {
      expect(failedListRequests).toHaveLength(2)
    })
  })

  it("asks to configure SMTP first when retry returns SMTP_NOT_CONFIGURED", async () => {
    failedEmails = [failedEmail(1, { to_email: "member@example.test" })]
    retryHandler = () => apiErrorResponse("SMTP_NOT_CONFIGURED", 409)
    installFetch()

    renderPage()
    await waitFor(() => {
      expect(failedTable().getByText("member@example.test")).not.toBeNull()
    })
    fireEvent.click(
      failedTable().getByRole("button", {
        name: i18n.t("godEmail.failedEmails.retryFor", {
          recipient: "member@example.test",
        }),
      }),
    )

    await waitFor(() => {
      expect(toast.error).toHaveBeenCalledWith(
        i18n.t("godEmail.failedEmails.smtpNotConfigured"),
      )
    })
    expect(failedListRequests).toHaveLength(1)
  })

  it("clamps a long last error and lets the admin expand it as plain text", async () => {
    const longError = `550 5.1.1 <member@example.test>: Recipient address rejected: ${"x".repeat(160)} <b>not html</b>`
    failedEmails = [failedEmail(1, { last_error: longError })]
    installFetch()

    renderPage()
    const region = await screen.findByRole("region", {
      name: i18n.t("godEmail.failedEmails.tableLabel"),
    })
    const row = within(region).getAllByRole("row")[1] as HTMLElement
    const errorText = within(row).getByTitle(longError)
    expect(errorText.textContent).toBe(longError)
    expect(errorText.className).toContain("line-clamp-2")
    expect(within(row).queryByText("not html")).toBeNull()

    const toggle = within(row).getByRole("button", {
      name: i18n.t("godEmail.failedEmails.showFull"),
    })
    expect(toggle.getAttribute("aria-expanded")).toBe("false")
    fireEvent.click(toggle)

    expect(errorText.className).not.toContain("line-clamp-2")
    expect(
      within(row)
        .getByRole("button", { name: i18n.t("godEmail.failedEmails.showLess") })
        .getAttribute("aria-expanded"),
    ).toBe("true")
  })

  it("clamps a long last error in the mobile card and lets the admin expand it", async () => {
    const longError = `550 5.1.1 <member@example.test>: Recipient address rejected: ${"x".repeat(160)}`
    failedEmails = [failedEmail(1, { last_error: longError })]
    installFetch()

    renderPage()
    const card = await screen.findByRole("article")
    const errorText = within(card).getByTitle(longError)
    expect(errorText.className).toContain("line-clamp-2")

    const toggle = within(card).getByRole("button", {
      name: i18n.t("godEmail.failedEmails.showFull"),
    })
    expect(toggle.getAttribute("aria-expanded")).toBe("false")
    fireEvent.click(toggle)

    expect(errorText.className).not.toContain("line-clamp-2")
    expect(
      within(card)
        .getByRole("button", { name: i18n.t("godEmail.failedEmails.showLess") })
        .getAttribute("aria-expanded"),
    ).toBe("true")
  })
})
