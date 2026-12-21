import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import type { ReactNode } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { toast } from "sonner"

import type {
  SmtpSettings,
  SmtpSettingsUpdate,
  SmtpTestRequest,
} from "@/api/endpoints/instance"
import { GodEmailPage } from "@/features/godmode/god-email-page"
import { i18n } from "@/lib/i18n"

vi.mock("sonner", () => ({
  toast: { success: vi.fn() },
}))

vi.mock("@tanstack/react-router", () => ({
  Link: ({ children, to }: { children: ReactNode; to: string }) => (
    <a href={to}>{children}</a>
  ),
}))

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

function applyPut(body: SmtpSettingsUpdate): Response {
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
})

afterEach(() => {
  cleanup()
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
  vi.mocked(toast.success).mockReset()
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
    expect(screen.getByText(i18n.t("godEmail.smtp.passwordSaved"))).not.toBeNull()
    expect(screen.getByRole("button", { name: "Remove password" })).not.toBeNull()
    expect((screen.getByRole("button", { name: "Save changes" }) as HTMLButtonElement).disabled).toBe(
      true,
    )
  })

  it("keeps the password key out of the PUT body when the password field is empty", async () => {
    saved = { ...CONFIGURED }
    installFetch()

    renderPage()
    const host = await waitForForm()
    fireEvent.change(host, { target: { value: "smtp2.example.test" } })
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }))

    await waitFor(() => {
      expect(putBodies).toHaveLength(1)
    })
    const body = putBodies[0] as unknown as Record<string, unknown>
    expect("password" in body).toBe(false)
    expect(body).toEqual({
      host: "smtp2.example.test",
      port: 587,
      username: "mailer",
      from_address: "no-reply@example.test",
      from_name: "Kinet",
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
    expect(host.getAttribute("aria-invalid")).toBeNull()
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
    const host = await waitForForm()
    fireEvent.change(host, { target: { value: "smtp2.example.test" } })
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

    expect(await screen.findByText(i18n.t("errors.NOT_FOUND"))).not.toBeNull()
    expect(screen.getByRole("button", { name: i18n.t("common.retry") })).not.toBeNull()
    expect(screen.queryByText(i18n.t("notFound.title"))).toBeNull()
    expect(screen.queryByLabelText("Host")).toBeNull()
  })
})
