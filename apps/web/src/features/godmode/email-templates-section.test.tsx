import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { toast } from "sonner"

import type {
  EmailTemplate,
  EmailTemplateKey,
  EmailTemplateLocale,
  EmailTemplatePreviewRequest,
  EmailTemplateUpdate,
} from "@/api/endpoints/instance"
import { EmailTemplatesSection } from "@/features/godmode/email-templates-section"
import { i18n } from "@/lib/i18n"

const mocks = vi.hoisted(() => ({
  route: {
    options: null as unknown,
    status: "idle" as "idle" | "blocked",
    proceed: vi.fn(),
    reset: vi.fn(),
  },
}))

vi.mock("sonner", () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}))

vi.mock("@tanstack/react-router", () => ({
  useBlocker: (options: unknown) => {
    mocks.route.options = options
    return {
      status: mocks.route.status,
      proceed: mocks.route.proceed,
      reset: mocks.route.reset,
    }
  },
}))

const NOW = "2026-12-20T03:00:00.000Z"

// Mirrors _VARIABLES in apps/api/src/modules/instance/email.py.
const VARIABLES: Record<EmailTemplateKey, readonly string[]> = {
  invite: ["inviter_name", "workspace_name", "activation_url", "expires_at"],
  password_reset: ["user_name", "reset_url", "expires_at"],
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

// Mirrors DEFAULT_EMAIL_TEMPLATES in apps/api/src/modules/instance/email.py.
function defaultTemplates(): EmailTemplate[] {
  return [
    {
      key: "invite",
      locale: "vi",
      subject: "Mời bạn tham gia {{workspace_name}}",
      body:
        "<p>Xin chào,</p>" +
        "<p>{{inviter_name}} mời bạn tham gia workspace " +
        "<strong>{{workspace_name}}</strong>.</p>" +
        '<p><a href="{{activation_url}}">Kích hoạt tài khoản</a></p>' +
        "<p>Liên kết hết hạn lúc {{expires_at}}.</p>",
      updated_at: NOW,
    },
    {
      key: "invite",
      locale: "en",
      subject: "You are invited to {{workspace_name}}",
      body:
        "<p>Hi,</p>" +
        "<p>{{inviter_name}} invited you to the " +
        "<strong>{{workspace_name}}</strong> workspace.</p>" +
        '<p><a href="{{activation_url}}">Activate your account</a></p>' +
        "<p>The link expires at {{expires_at}}.</p>",
      updated_at: NOW,
    },
    {
      key: "password_reset",
      locale: "vi",
      subject: "Đặt lại mật khẩu Kinet",
      body:
        "<p>Xin chào {{user_name}},</p>" +
        "<p>Chúng tôi nhận được yêu cầu đặt lại mật khẩu của bạn.</p>" +
        '<p><a href="{{reset_url}}">Đặt lại mật khẩu</a></p>' +
        "<p>Liên kết hết hạn lúc {{expires_at}}.</p>",
      updated_at: NOW,
    },
    {
      key: "password_reset",
      locale: "en",
      subject: "Reset your Kinet password",
      body:
        "<p>Hi {{user_name}},</p>" +
        "<p>We received a request to reset your password.</p>" +
        '<p><a href="{{reset_url}}">Reset password</a></p>' +
        "<p>The link expires at {{expires_at}}.</p>",
      updated_at: NOW,
    },
  ]
}

let templates: EmailTemplate[] = []
let listRequests: string[] = []
let previewRequests: Array<{ path: string; body: EmailTemplatePreviewRequest }> = []
let saveRequests: Array<{ path: string; body: EmailTemplateUpdate }> = []
let listHandler: ((url: URL) => Response | Promise<Response>) | null = null
let previewHandler:
  | ((
      key: EmailTemplateKey,
      locale: EmailTemplateLocale,
      body: EmailTemplatePreviewRequest,
    ) => Response | Promise<Response>)
  | null = null
let saveHandler:
  | ((
      key: EmailTemplateKey,
      locale: EmailTemplateLocale,
      body: EmailTemplateUpdate,
    ) => Response | Promise<Response>)
  | null = null

function placeholderPattern() {
  // Mirrors _PLACEHOLDER in apps/api/src/modules/instance/email.py.
  return /{{\s*([\s\S]*?)\s*}}/g
}

// Mirrors validate_template_variables in apps/api/src/modules/instance/email.py.
function validateVariables(
  key: EmailTemplateKey,
  subject: string,
  body: string,
): string[] {
  const allowed = new Set(VARIABLES[key])
  const source = subject + body
  const placeholders = new Set<string>()
  for (const match of source.matchAll(placeholderPattern())) {
    placeholders.add((match[1] ?? "").trim())
  }
  const malformed = source.replace(placeholderPattern(), "")
  if (malformed.includes("{{") || malformed.includes("}}")) {
    placeholders.add("malformed")
  }
  return [...placeholders]
    .filter((name) => !allowed.has(name))
    .sort((a, b) => (a < b ? -1 : a > b ? 1 : 0))
}

function escapeHtml(value: string) {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#x27;")
}

// Mirrors _sample_variables in apps/api/src/modules/instance/service.py with
// the default PUBLIC_URL from apps/api/src/core/config.py.
function sampleVariables(key: EmailTemplateKey): Record<string, string> {
  const expiresAt = "2026-12-22 12:00 UTC"
  if (key === "invite") {
    return {
      inviter_name: "A & B",
      workspace_name: "Example workspace",
      activation_url: "http://localhost:3101/activate#token=sample",
      expires_at: expiresAt,
    }
  }
  return {
    user_name: "A & B",
    reset_url: "http://localhost:3101/reset#token=sample",
    expires_at: expiresAt,
  }
}

// Mirrors render_template in apps/api/src/modules/instance/email.py.
function renderTemplate(key: EmailTemplateKey, subject: string, body: string) {
  const unknown = validateVariables(key, subject, body)
  if (unknown.length > 0) {
    return {
      error: {
        code: "TEMPLATE_VARIABLE_UNKNOWN",
        status: 422,
        params: { variables: unknown },
      },
    }
  }
  const values = sampleVariables(key)
  const substitute = (value: string, escape: boolean) =>
    value.replace(placeholderPattern(), (_, raw: string) => {
      const rendered = values[raw.trim()] ?? ""
      return escape ? escapeHtml(rendered) : rendered
    })
  const renderedSubject = substitute(subject, false)
  if (renderedSubject.includes("\r") || renderedSubject.includes("\n")) {
    return {
      error: { code: "BAD_REQUEST", status: 400, params: { field: "subject" } },
    }
  }
  return { body: { subject: renderedSubject, body: substitute(body, true) } }
}

// Mirrors preview_email_template in apps/api/src/modules/instance/service.py.
function previewTemplate(
  key: EmailTemplateKey,
  locale: EmailTemplateLocale,
  payload: EmailTemplatePreviewRequest,
) {
  if (payload.subject != null && /[\r\n]/.test(payload.subject)) {
    return {
      error: "VALIDATION_FAILED",
      status: 422,
      params: { errors: [{ loc: ["body", "subject"], type: "value_error" }] },
    }
  }
  if (payload.body != null && payload.body.length < 1) {
    return {
      error: "VALIDATION_FAILED",
      status: 422,
      params: { errors: [{ loc: ["body", "body"], type: "value_error" }] },
    }
  }
  const row = templates.find(
    (item) => item.key === key && item.locale === locale,
  )
  if (!row) return { error: "NOT_FOUND", status: 404 }
  const subject = payload.subject != null ? payload.subject.trim() : row.subject
  const body = payload.body != null ? payload.body : row.body
  const rendered = renderTemplate(key, subject, body)
  if (rendered.error) {
    return {
      error: rendered.error.code,
      status: rendered.error.status,
      params: rendered.error.params,
    }
  }
  return { body: rendered.body }
}

// Mirrors update_email_template in apps/api/src/modules/instance/service.py.
function updateTemplate(
  key: EmailTemplateKey,
  locale: EmailTemplateLocale,
  payload: EmailTemplateUpdate,
) {
  const errors: Array<{ loc: string[]; type: string }> = []
  const subject = payload.subject.trim()
  if (subject.length < 1 || subject.length > 300) {
    errors.push({ loc: ["body", "subject"], type: "string_too_short" })
  }
  if (/[\r\n]/.test(payload.subject)) {
    errors.push({ loc: ["body", "subject"], type: "value_error" })
  }
  if (payload.body.length < 1) {
    errors.push({ loc: ["body", "body"], type: "string_too_short" })
  }
  if (errors.length > 0) {
    return {
      error: "VALIDATION_FAILED",
      status: 422,
      params: { errors },
    }
  }
  const unknown = validateVariables(key, subject, payload.body)
  if (unknown.length > 0) {
    return {
      error: "TEMPLATE_VARIABLE_UNKNOWN",
      status: 422,
      params: { variables: unknown },
    }
  }
  let row = templates.find((item) => item.key === key && item.locale === locale)
  if (!row) {
    row = { key, locale, subject: "", body: "", updated_at: NOW }
    templates.push(row)
  }
  row.subject = subject
  row.body = payload.body
  row.updated_at = "2026-12-21T03:00:00.000Z"
  return { body: { ...row } }
}

// Mirrors list_email_templates in apps/api/src/modules/instance/service.py.
function listTemplates(url: URL) {
  const limitParam = url.searchParams.get("limit")
  const limit = limitParam === null ? 50 : Number(limitParam)
  if (!Number.isInteger(limit) || limit < 1 || limit > 200) {
    return { error: "VALIDATION_FAILED", status: 422 }
  }
  const cursor = url.searchParams.get("cursor")
  let rows = [...templates]
  if (cursor) {
    const valid = /^(invite|password_reset):(vi|en)$/.test(cursor)
    if (!valid) return { error: "BAD_REQUEST", status: 400 }
    const [key, locale] = cursor.split(":")
    rows = rows.filter(
      (item) =>
        item.key > key! ||
        (item.key === key && item.locale > locale!),
    )
  }
  rows.sort((a, b) =>
    a.key !== b.key ? (a.key < b.key ? -1 : 1) : a.locale < b.locale ? -1 : 1,
  )
  const hasMore = rows.length > limit
  const items = rows.slice(0, limit).map((item) => ({ ...item }))
  return {
    body: {
      items,
      next_cursor: hasMore
        ? `${items[items.length - 1]!.key}:${items[items.length - 1]!.locale}`
        : null,
    },
  }
}

function installFetch() {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const parsed = new URL(url, "http://localhost")
    const method = init?.method ?? "GET"
    if (
      parsed.pathname === "/api/v1/instance/email-templates" &&
      method === "GET"
    ) {
      listRequests.push(parsed.search)
      if (listHandler) return listHandler(parsed)
      const result = listTemplates(parsed)
      if (result.error) {
        return apiErrorResponse(result.error, result.status ?? 422)
      }
      return jsonResponse(result.body)
    }
    const previewMatch = parsed.pathname.match(
      /^\/api\/v1\/instance\/email-templates\/(invite|password_reset)\/(vi|en)\/preview$/,
    )
    if (previewMatch && method === "POST") {
      const key = previewMatch[1] as EmailTemplateKey
      const locale = previewMatch[2] as EmailTemplateLocale
      const body = JSON.parse(String(init?.body)) as EmailTemplatePreviewRequest
      previewRequests.push({ path: parsed.pathname, body })
      if (previewHandler) return previewHandler(key, locale, body)
      const result = previewTemplate(key, locale, body)
      if (result.error) {
        return apiErrorResponse(
          result.error,
          result.status ?? 422,
          result.params ?? null,
        )
      }
      return jsonResponse(result.body)
    }
    const saveMatch = parsed.pathname.match(
      /^\/api\/v1\/instance\/email-templates\/(invite|password_reset)\/(vi|en)$/,
    )
    if (saveMatch && method === "PUT") {
      const key = saveMatch[1] as EmailTemplateKey
      const locale = saveMatch[2] as EmailTemplateLocale
      const body = JSON.parse(String(init?.body)) as EmailTemplateUpdate
      saveRequests.push({ path: parsed.pathname, body })
      if (saveHandler) return saveHandler(key, locale, body)
      const result = updateTemplate(key, locale, body)
      if (result.error) {
        return apiErrorResponse(
          result.error,
          result.status ?? 422,
          result.params ?? null,
        )
      }
      return jsonResponse(result.body)
    }
    throw new Error(`Unexpected request: ${method} ${url}`)
  })
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

function renderSection() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const wrap = () => (
    <QueryClientProvider client={queryClient}>
      <EmailTemplatesSection />
    </QueryClientProvider>
  )
  const result = render(wrap())
  return { ...result, queryClient, rerenderSection: () => result.rerender(wrap()) }
}

async function waitForForm() {
  return (await screen.findByLabelText(
    i18n.t("godEmail.templates.subject"),
  )) as HTMLInputElement
}

async function chooseOption(trigger: HTMLElement, optionName: string) {
  fireEvent.click(trigger)
  const option = await screen.findByRole("option", { name: optionName })
  fireEvent.pointerDown(option, { pointerType: "mouse" })
  fireEvent.click(option)
}

function keySelect() {
  return screen.getByLabelText(i18n.t("godEmail.templates.key"))
}

function localeSelect() {
  return screen.getByLabelText(i18n.t("godEmail.templates.locale"))
}

beforeEach(() => {
  i18n.changeLanguage("en")
  vi.stubEnv("VITE_API_URL", "")
  templates = defaultTemplates()
  listRequests = []
  previewRequests = []
  saveRequests = []
  listHandler = null
  previewHandler = null
  saveHandler = null
  mocks.route.options = null
  mocks.route.status = "idle"
  mocks.route.proceed.mockReset()
  mocks.route.reset.mockReset()
})

afterEach(() => {
  cleanup()
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
  vi.mocked(toast.success).mockReset()
  vi.mocked(toast.error).mockReset()
})

describe("EmailTemplatesSection", () => {
  it("loads the selected template, lists its variables, and disables Save until edited", async () => {
    installFetch()

    renderSection()
    const subject = await waitForForm()
    const body = screen.getByLabelText(
      i18n.t("godEmail.templates.body"),
    ) as HTMLTextAreaElement

    expect(subject.value).toBe("You are invited to {{workspace_name}}")
    expect(body.value).toContain("{{activation_url}}")
    for (const variable of VARIABLES.invite) {
      expect(
        screen.getByRole("button", { name: `{{${variable}}}` }),
      ).not.toBeNull()
    }
    expect(listRequests).toEqual(["?limit=50"])
    const save = screen.getByRole("button", {
      name: i18n.t("godEmail.templates.save"),
    }) as HTMLButtonElement
    expect(save.disabled).toBe(true)

    fireEvent.change(subject, { target: { value: "New subject" } })
    expect(save.disabled).toBe(false)
  })

  it("follows the UI language for the default template locale until the user picks one", async () => {
    await i18n.changeLanguage("vi")
    installFetch()

    renderSection()
    const subject = await waitForForm()
    expect(subject.value).toBe("Mời bạn tham gia {{workspace_name}}")

    await act(async () => {
      await i18n.changeLanguage("en")
    })
    await waitFor(() => {
      expect(
        (screen.getByLabelText(
          i18n.t("godEmail.templates.subject"),
        ) as HTMLInputElement).value,
      ).toBe("You are invited to {{workspace_name}}")
    })

    await chooseOption(localeSelect(), i18n.t("language.vi"))
    expect(
      (screen.getByLabelText(
        i18n.t("godEmail.templates.subject"),
      ) as HTMLInputElement).value,
    ).toBe("Mời bạn tham gia {{workspace_name}}")
  })

  it("keeps the draft and its template locale when the UI language changes mid-edit", async () => {
    await i18n.changeLanguage("vi")
    installFetch()

    renderSection()
    const subject = await waitForForm()
    fireEvent.change(subject, { target: { value: "BẢN NHÁP CHƯA LƯU" } })

    await act(async () => {
      await i18n.changeLanguage("en")
    })

    await waitFor(() => {
      expect(
        (screen.getByLabelText(
          i18n.t("godEmail.templates.subject"),
        ) as HTMLInputElement).value,
      ).toBe("BẢN NHÁP CHƯA LƯU")
    })
    expect(localeSelect().textContent).toContain(i18n.t("language.vi"))
    const save = screen.getByRole("button", {
      name: i18n.t("godEmail.templates.save"),
    }) as HTMLButtonElement
    expect(save.disabled).toBe(false)
  })

  it("inserts variables at the cursor in both subject and body and moves the caret after them", async () => {
    installFetch()

    renderSection()
    const subject = await waitForForm()
    const body = screen.getByLabelText(
      i18n.t("godEmail.templates.body"),
    ) as HTMLTextAreaElement

    fireEvent.focus(subject)
    subject.setSelectionRange(8, 8)
    fireEvent.click(screen.getByRole("button", { name: "{{workspace_name}}" }))

    const subjectInserted = "{{workspace_name}}"
    expect(subject.value).toBe(
      "You are invited to {{workspace_name}}".slice(0, 8) +
        subjectInserted +
        "You are invited to {{workspace_name}}".slice(8),
    )
    await waitFor(() => {
      expect(subject.selectionStart).toBe(8 + subjectInserted.length)
      expect(subject.selectionEnd).toBe(8 + subjectInserted.length)
    })
    expect(document.activeElement).toBe(subject)

    const originalBody = body.value
    fireEvent.focus(body)
    body.setSelectionRange(3, 3)
    fireEvent.click(screen.getByRole("button", { name: "{{inviter_name}}" }))

    const bodyInserted = "{{inviter_name}}"
    expect(body.value).toBe(
      originalBody.slice(0, 3) + bodyInserted + originalBody.slice(3),
    )
    await waitFor(() => {
      expect(body.selectionStart).toBe(3 + bodyInserted.length)
      expect(body.selectionEnd).toBe(3 + bodyInserted.length)
    })
    expect(document.activeElement).toBe(body)
  })

  it("lists password reset variables after switching the template", async () => {
    installFetch()

    renderSection()
    await waitForForm()

    await chooseOption(
      keySelect(),
      i18n.t("godEmail.templates.keys.password_reset"),
    )

    await waitFor(() => {
      expect(
        (screen.getByLabelText(
          i18n.t("godEmail.templates.subject"),
        ) as HTMLInputElement).value,
      ).toBe("Reset your Kinet password")
    })
    for (const variable of VARIABLES.password_reset) {
      expect(
        screen.getByRole("button", { name: `{{${variable}}}` }),
      ).not.toBeNull()
    }
    expect(screen.queryByRole("button", { name: "{{inviter_name}}" })).toBeNull()
  })

  it("blocks Enter in the subject and strips line breaks on input and paste", async () => {
    installFetch()

    renderSection()
    const subject = await waitForForm()

    const enterNotCanceled = fireEvent.keyDown(subject, { key: "Enter" })
    expect(enterNotCanceled).toBe(false)

    fireEvent.change(subject, {
      target: { value: "Hello\nworld\r\n" },
    })
    expect(subject.value).toBe("Helloworld")

    subject.focus()
    subject.setSelectionRange(5, 5)
    fireEvent.paste(subject, {
      clipboardData: {
        getData: () => "\nPasted\r\n line",
      },
    })
    expect(subject.value).toBe("HelloPasted lineworld")
    expect(
      (screen.getByLabelText(
        i18n.t("godEmail.templates.subject"),
      ) as HTMLInputElement).value,
    ).toBe("HelloPasted lineworld")
  })

  it("previews unsaved subject and body in a sandboxed iframe with srcdoc", async () => {
    installFetch()

    renderSection()
    const subject = await waitForForm()
    const body = screen.getByLabelText(
      i18n.t("godEmail.templates.body"),
    ) as HTMLTextAreaElement

    fireEvent.change(subject, {
      target: {
        value: "Invite to {{workspace_name}} <b>raw</b>",
      },
    })
    fireEvent.change(body, {
      target: {
        value:
          "<p>{{inviter_name}} joined {{workspace_name}}</p><script>document.title = 'pwned'</script>",
      },
    })
    previewRequests = []
    fireEvent.click(
      screen.getByRole("button", { name: i18n.t("godEmail.templates.preview") }),
    )

    await waitFor(() => {
      expect(previewRequests).toHaveLength(1)
    })
    expect(previewRequests[0]).toEqual({
      path: "/api/v1/instance/email-templates/invite/en/preview",
      body: {
        subject: "Invite to {{workspace_name}} <b>raw</b>",
        body: "<p>{{inviter_name}} joined {{workspace_name}}</p><script>document.title = 'pwned'</script>",
      },
    })

    const preview = await screen.findByRole("region", {
      name: i18n.t("godEmail.templates.previewTitle"),
    })
    const renderedSubject = "Invite to Example workspace <b>raw</b>"
    const subjectText = within(preview).getByText(renderedSubject)
    expect(subjectText.querySelector("b")).toBeNull()
    expect(subjectText.textContent).toBe(renderedSubject)

    const iframe = within(preview).getByTitle(
      i18n.t("godEmail.templates.previewIframeTitle"),
    ) as HTMLIFrameElement
    expect(iframe.hasAttribute("sandbox")).toBe(true)
    expect(iframe.getAttribute("sandbox")).toBe("")
    expect(iframe.getAttribute("sandbox")).not.toContain("allow-scripts")
    expect(iframe.getAttribute("sandbox")).not.toContain("allow-same-origin")
    expect(iframe.getAttribute("srcdoc")).toBe(
      "<p>A &amp; B joined Example workspace</p><script>document.title = 'pwned'</script>",
    )
  })

  it("names unknown variables and the malformed marker on preview and save", async () => {
    installFetch()

    renderSection()
    const subject = await waitForForm()
    const body = screen.getByLabelText(
      i18n.t("godEmail.templates.body"),
    ) as HTMLTextAreaElement

    fireEvent.change(body, {
      target: { value: "<p>{{bad_var}} {{</p>" },
    })
    fireEvent.click(
      screen.getByRole("button", { name: i18n.t("godEmail.templates.preview") }),
    )
    const previewError = `${i18n.t("godEmail.templates.unknownVariables", {
      names: "{{bad_var}}",
    })} ${i18n.t("godEmail.templates.malformed", {
      open: "{{",
      close: "}}",
    })}`
    expect(await screen.findByText(previewError)).not.toBeNull()

    fireEvent.change(body, {
      target: { value: "<p>{{ghost}}</p>" },
    })
    fireEvent.click(
      screen.getByRole("button", { name: i18n.t("godEmail.templates.save") }),
    )
    const saveError = i18n.t("godEmail.templates.unknownVariables", {
      names: "{{ghost}}",
    })
    expect(
      await screen.findByText(saveError),
    ).not.toBeNull()
    expect(saveRequests).toHaveLength(1)
    expect(saveRequests[0]?.body.body).toBe("<p>{{ghost}}</p>")
    expect(toast.success).not.toHaveBeenCalled()
    expect(
      templates.find((item) => item.key === "invite" && item.locale === "en")
        ?.body,
    ).toContain("{{inviter_name}}")
    expect(subject.getAttribute("aria-invalid")).toBeNull()
  })

  it("maps VALIDATION_FAILED to the field named by loc", async () => {
    installFetch()
    saveHandler = () =>
      apiErrorResponse("VALIDATION_FAILED", 422, {
        errors: [{ loc: ["body", "body"], type: "string_too_short" }],
      })

    renderSection()
    const subject = await waitForForm()
    const body = screen.getByLabelText(
      i18n.t("godEmail.templates.body"),
    ) as HTMLTextAreaElement

    fireEvent.change(subject, { target: { value: "Changed" } })
    fireEvent.click(
      screen.getByRole("button", { name: i18n.t("godEmail.templates.save") }),
    )

    expect(
      await screen.findByText(i18n.t("errors.VALIDATION_FAILED")),
    ).not.toBeNull()
    expect(body.getAttribute("aria-invalid")).toBe("true")
    const bodyField = body.closest('[data-slot="field"]') as HTMLElement
    expect(bodyField.getAttribute("data-invalid")).toBe("true")
    expect(
      within(bodyField).getByText(i18n.t("errors.VALIDATION_FAILED")),
    ).not.toBeNull()
    expect(subject.getAttribute("aria-invalid")).toBeNull()
    expect(screen.queryByText(i18n.t("auth.errorTitle"))).toBeNull()
  })

  it("prompts before switching template with unsaved changes and keeps the draft on cancel", async () => {
    installFetch()

    renderSection()
    const subject = await waitForForm()
    fireEvent.change(subject, { target: { value: "Unsaved draft" } })

    await chooseOption(
      keySelect(),
      i18n.t("godEmail.templates.keys.password_reset"),
    )

    const dialog = await screen.findByRole("alertdialog")
    expect(
      within(dialog).getByText(i18n.t("godEmail.templates.discardTitle")),
    ).not.toBeNull()
    fireEvent.click(
      within(dialog).getByRole("button", {
        name: i18n.t("godEmail.templates.stay"),
      }),
    )

    await waitFor(() => {
      expect(screen.queryByRole("alertdialog")).toBeNull()
    })
    const subjectAfterCancel = screen.getByLabelText(
      i18n.t("godEmail.templates.subject"),
    ) as HTMLInputElement
    expect(subjectAfterCancel.value).toBe("Unsaved draft")
    expect(keySelect().textContent).toContain(
      i18n.t("godEmail.templates.keys.invite"),
    )

    await chooseOption(
      keySelect(),
      i18n.t("godEmail.templates.keys.password_reset"),
    )
    const secondDialog = await screen.findByRole("alertdialog")
    fireEvent.click(
      within(secondDialog).getByRole("button", {
        name: i18n.t("godEmail.templates.discardChanges"),
      }),
    )

    await waitFor(() => {
      expect(
        (screen.getByLabelText(
          i18n.t("godEmail.templates.subject"),
        ) as HTMLInputElement).value,
      ).toBe("Reset your Kinet password")
    })
    expect(screen.queryByRole("alertdialog")).toBeNull()
    expect(keySelect().textContent).toContain(
      i18n.t("godEmail.templates.keys.password_reset"),
    )
  })

  it("prompts before switching locale with unsaved changes", async () => {
    installFetch()

    renderSection()
    const subject = await waitForForm()
    fireEvent.change(subject, { target: { value: "Unsaved draft" } })

    await chooseOption(localeSelect(), i18n.t("language.vi"))

    const dialog = await screen.findByRole("alertdialog")
    fireEvent.click(
      within(dialog).getByRole("button", {
        name: i18n.t("godEmail.templates.stay"),
      }),
    )
    await waitFor(() => {
      expect(screen.queryByRole("alertdialog")).toBeNull()
    })
    expect(
      (screen.getByLabelText(
        i18n.t("godEmail.templates.subject"),
      ) as HTMLInputElement).value,
    ).toBe("Unsaved draft")
    expect(localeSelect().textContent).toContain(i18n.t("language.en"))

    await chooseOption(localeSelect(), i18n.t("language.vi"))
    const secondDialog = await screen.findByRole("alertdialog")
    fireEvent.click(
      within(secondDialog).getByRole("button", {
        name: i18n.t("godEmail.templates.discardChanges"),
      }),
    )
    await waitFor(() => {
      expect(
        (screen.getByLabelText(
          i18n.t("godEmail.templates.subject"),
        ) as HTMLInputElement).value,
      ).toBe("Mời bạn tham gia {{workspace_name}}")
    })
  })

  it("registers the router blocker for leaving the page and resolves stay or discard", async () => {
    installFetch()
    const { rerenderSection } = renderSection()
    const subject = await waitForForm()

    fireEvent.change(subject, { target: { value: "Unsaved draft" } })
    const options = mocks.route.options as {
      enableBeforeUnload: boolean
      shouldBlockFn: (args: {
        current: { pathname: string }
        next: { pathname: string }
      }) => boolean
    }
    expect(options.enableBeforeUnload).toBe(true)
    expect(
      options.shouldBlockFn({
        current: { pathname: "/god/email" },
        next: { pathname: "/god/settings" },
      }),
    ).toBe(true)
    expect(
      options.shouldBlockFn({
        current: { pathname: "/god/email" },
        next: { pathname: "/god/email" },
      }),
    ).toBe(false)

    mocks.route.status = "blocked"
    rerenderSection()
    const dialog = await screen.findByRole("alertdialog")
    fireEvent.click(
      within(dialog).getByRole("button", {
        name: i18n.t("godEmail.templates.stay"),
      }),
    )
    expect(mocks.route.reset).toHaveBeenCalled()
    expect(
      (screen.getByLabelText(
        i18n.t("godEmail.templates.subject"),
      ) as HTMLInputElement).value,
    ).toBe("Unsaved draft")

    mocks.route.status = "blocked"
    rerenderSection()
    const secondDialog = await screen.findByRole("alertdialog")
    fireEvent.click(
      within(secondDialog).getByRole("button", {
        name: i18n.t("godEmail.templates.discardChanges"),
      }),
    )
    expect(mocks.route.proceed).toHaveBeenCalled()
  })

  it("sends only one PUT when Save is clicked twice", async () => {
    installFetch()
    let release: () => void = () => {}
    saveHandler = async (key, locale, body) => {
      await new Promise<void>((resolve) => {
        release = resolve
      })
      const result = updateTemplate(key, locale, body)
      return jsonResponse(result.body)
    }

    renderSection()
    const subject = await waitForForm()
    fireEvent.change(subject, { target: { value: "Saved subject" } })
    const save = screen.getByRole("button", {
      name: i18n.t("godEmail.templates.save"),
    }) as HTMLButtonElement
    fireEvent.click(save)
    fireEvent.click(save)

    await waitFor(() => {
      expect(saveRequests).toHaveLength(1)
    })
    expect(saveRequests[0]).toEqual({
      path: "/api/v1/instance/email-templates/invite/en",
      body: {
        subject: "Saved subject",
        body: defaultTemplates()[1]!.body,
      },
    })
    expect(save.disabled).toBe(true)

    release()
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(
        i18n.t("godEmail.templates.saved"),
      )
    })
    expect(saveRequests).toHaveLength(1)
    await waitFor(() => {
      expect(save.disabled).toBe(true)
      expect(subject.value).toBe("Saved subject")
    })
    expect(
      templates.find((item) => item.key === "invite" && item.locale === "en")
        ?.subject,
    ).toBe("Saved subject")
  })
})
