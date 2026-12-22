import { afterEach, describe, expect, it, vi } from "vitest"

import type { ApiErrorParams } from "@/api/client"
import {
  getInstanceSettings,
  getSmtpSettings,
  listEmailTemplates,
  listFailedEmails,
  previewEmailTemplate,
  retryFailedEmail,
  testSmtp,
  updateEmailTemplate,
  updateInstanceSettings,
  updateSmtpSettings,
} from "@/api/endpoints/instance"

const apiErrors: Array<{
  code: string
  status: number
  params: ApiErrorParams
  call: () => Promise<unknown>
}> = [
  {
    code: "UNAUTHENTICATED",
    status: 401,
    params: null,
    call: () => getInstanceSettings(),
  },
  {
    code: "NOT_FOUND",
    status: 404,
    params: null,
    call: () => getInstanceSettings(),
  },
  {
    code: "VALIDATION_FAILED",
    status: 422,
    params: { errors: [{ loc: ["body", "timezone"], type: "value_error" }] },
    call: () => updateInstanceSettings({ timezone: "Not/A_Timezone" }),
  },
  {
    code: "SMTP_NOT_CONFIGURED",
    status: 409,
    params: null,
    call: () => testSmtp({ to: null }),
  },
  {
    code: "SMTP_SEND_FAILED",
    status: 502,
    params: { message: "Connection refused" },
    call: () => testSmtp({ to: "ops@example.test" }),
  },
  {
    code: "VALIDATION_FAILED",
    status: 422,
    params: { errors: [{ loc: ["body", "from_name"], type: "value_error" }] },
    call: () =>
      updateSmtpSettings({
        host: "smtp.example.test",
        port: 587,
        from_address: "no-reply@example.test",
        from_name: "Kinet",
        use_tls: true,
      }),
  },
  {
    code: "TEMPLATE_VARIABLE_UNKNOWN",
    status: 422,
    params: { variables: ["missing_url", "malformed"] },
    call: () =>
      previewEmailTemplate("invite", "en", {
        subject: "Hello {{missing_url}}",
        body: "<p>{{workspace_name}} {{</p>",
      }),
  },
  {
    code: "VALIDATION_FAILED",
    status: 422,
    params: { errors: [{ loc: ["body", "subject"], type: "value_error" }] },
    call: () =>
      updateEmailTemplate("invite", "en", {
        subject: "",
        body: "<p>Hi</p>",
      }),
  },
]

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  })
}

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

describe("instance settings endpoints", () => {
  it("reads the instance timezone", async () => {
    vi.stubEnv("VITE_API_URL", "")
    const fetchMock = vi.fn(async () =>
      jsonResponse({ timezone: "Asia/Ho_Chi_Minh" }),
    )
    vi.stubGlobal("fetch", fetchMock)

    await expect(getInstanceSettings()).resolves.toEqual({
      timezone: "Asia/Ho_Chi_Minh",
    })
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/instance/settings",
      expect.objectContaining({ credentials: "include" }),
    )
  })

  it("sends only the timezone when updating instance settings", async () => {
    vi.stubEnv("VITE_API_URL", "")
    const fetchMock = vi.fn(async () =>
      jsonResponse({ timezone: "America/Los_Angeles" }),
    )
    vi.stubGlobal("fetch", fetchMock)

    await expect(
      updateInstanceSettings({ timezone: "America/Los_Angeles" }),
    ).resolves.toEqual({ timezone: "America/Los_Angeles" })
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/instance/settings",
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify({ timezone: "America/Los_Angeles" }),
        credentials: "include",
      }),
    )
  })

  it.each(apiErrors)(
    "preserves the $code API error from $status",
    async ({ code, status, params, call }) => {
      vi.stubEnv("VITE_API_URL", "")
      vi.stubGlobal(
        "fetch",
        vi.fn(async () => jsonResponse({ error: { code, params } }, status)),
      )

      await expect(call()).rejects.toMatchObject({ code, status, params })
    },
  )
})

describe("SMTP settings endpoints", () => {
  it("reads null when SMTP is not configured", async () => {
    vi.stubEnv("VITE_API_URL", "")
    vi.stubGlobal("fetch", vi.fn(async () => jsonResponse(null)))

    await expect(getSmtpSettings()).resolves.toBeNull()
  })

  it("reads SMTP settings without a password", async () => {
    vi.stubEnv("VITE_API_URL", "")
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({
          host: "smtp.example.test",
          port: 587,
          username: "mailer",
          from_address: "no-reply@example.test",
          from_name: "Kinet",
          use_tls: true,
          has_password: true,
        }),
      ),
    )

    const settings = await getSmtpSettings()

    expect(settings).toEqual({
      host: "smtp.example.test",
      port: 587,
      username: "mailer",
      from_address: "no-reply@example.test",
      from_name: "Kinet",
      use_tls: true,
      has_password: true,
    })
    expect(settings).not.toHaveProperty("password")
  })

  it("replaces the SMTP settings with PUT", async () => {
    vi.stubEnv("VITE_API_URL", "")
    const fetchMock = vi.fn(async () =>
      jsonResponse({
        host: "smtp.example.test",
        port: 465,
        username: null,
        from_address: "no-reply@example.test",
        from_name: "Kinet",
        use_tls: true,
        has_password: true,
      }),
    )
    vi.stubGlobal("fetch", fetchMock)

    await updateSmtpSettings({
      host: "smtp.example.test",
      port: 465,
      username: null,
      password: "s3cret",
      from_address: "no-reply@example.test",
      from_name: "Kinet",
      use_tls: true,
    })

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/instance/smtp",
      expect.objectContaining({
        method: "PUT",
        body: JSON.stringify({
          host: "smtp.example.test",
          port: 465,
          username: null,
          password: "s3cret",
          from_address: "no-reply@example.test",
          from_name: "Kinet",
          use_tls: true,
        }),
        credentials: "include",
      }),
    )
  })

  it("sends the test recipient and resolves on 204", async () => {
    vi.stubEnv("VITE_API_URL", "")
    const fetchMock = vi.fn(async () => new Response(null, { status: 204 }))
    vi.stubGlobal("fetch", fetchMock)

    await expect(testSmtp({ to: "ops@example.test" })).resolves.toBeUndefined()
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/instance/smtp/test",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ to: "ops@example.test" }),
        credentials: "include",
      }),
    )
  })
})

describe("failed email endpoints", () => {
  const failedEmail = {
    id: "00000000-0000-4000-8000-000000000001",
    kind: "invite",
    to_email: "member@example.test",
    attempts: 3,
    status: "failed",
    last_error: "550 5.1.1 mailbox unavailable",
    next_attempt_at: null,
    created_at: "2026-12-20T03:00:00.000Z",
  }

  it("lists failed emails with a limit and no cursor on the first page", async () => {
    vi.stubEnv("VITE_API_URL", "")
    const fetchMock = vi.fn(async () =>
      jsonResponse({ items: [failedEmail], next_cursor: "cursor-2" }),
    )
    vi.stubGlobal("fetch", fetchMock)

    await expect(listFailedEmails(null)).resolves.toEqual({
      items: [failedEmail],
      next_cursor: "cursor-2",
    })
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/instance/failed-emails?limit=50",
      expect.objectContaining({ credentials: "include" }),
    )
  })

  it("sends the cursor when loading more failed emails", async () => {
    vi.stubEnv("VITE_API_URL", "")
    const fetchMock = vi.fn(async () => jsonResponse({ items: [], next_cursor: null }))
    vi.stubGlobal("fetch", fetchMock)

    await listFailedEmails("00000000-0000-4000-8000-000000000050")

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/instance/failed-emails?limit=50&cursor=00000000-0000-4000-8000-000000000050",
      expect.objectContaining({ credentials: "include" }),
    )
  })

  it("retries a failed email with POST and returns the queued email from 202", async () => {
    vi.stubEnv("VITE_API_URL", "")
    const queued = {
      ...failedEmail,
      attempts: 0,
      status: "pending",
      last_error: null,
      next_attempt_at: "2026-12-20T03:05:00.000Z",
    }
    const fetchMock = vi.fn(async () => jsonResponse(queued, 202))
    vi.stubGlobal("fetch", fetchMock)

    await expect(retryFailedEmail(failedEmail.id)).resolves.toEqual(queued)
    expect(fetchMock).toHaveBeenCalledWith(
      `/api/v1/instance/failed-emails/${failedEmail.id}/retry`,
      expect.objectContaining({ method: "POST", credentials: "include" }),
    )
  })

  it.each([
    ["CONFLICT", 409],
    ["NOT_FOUND", 404],
    ["SMTP_NOT_CONFIGURED", 409],
  ])("preserves the %s API error from retry", async (code, status) => {
    vi.stubEnv("VITE_API_URL", "")
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse({ error: { code, params: null } }, status)),
    )

    await expect(retryFailedEmail(failedEmail.id)).rejects.toMatchObject({
      code,
      status,
      params: null,
    })
  })
})

describe("email template endpoints", () => {
  // Mirrors EmailTemplateRead in apps/api/src/modules/instance/schemas.py.
  const template = {
    key: "invite",
    locale: "en",
    subject: "You are invited to {{workspace_name}}",
    body: "<p>Hi {{inviter_name}}, join {{workspace_name}}.</p>",
    updated_at: "2026-12-20T03:00:00.000Z",
  }

  it("lists email templates with a limit and no cursor on the first page", async () => {
    vi.stubEnv("VITE_API_URL", "")
    const fetchMock = vi.fn(async () =>
      jsonResponse({ items: [template], next_cursor: "invite:en" }),
    )
    vi.stubGlobal("fetch", fetchMock)

    await expect(listEmailTemplates(null)).resolves.toEqual({
      items: [template],
      next_cursor: "invite:en",
    })
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/instance/email-templates?limit=50",
      expect.objectContaining({ credentials: "include" }),
    )
  })

  it("sends the cursor when loading more email templates", async () => {
    vi.stubEnv("VITE_API_URL", "")
    const fetchMock = vi.fn(async () =>
      jsonResponse({ items: [], next_cursor: null }),
    )
    vi.stubGlobal("fetch", fetchMock)

    await listEmailTemplates("invite:en")

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/instance/email-templates?limit=50&cursor=invite%3Aen",
      expect.objectContaining({ credentials: "include" }),
    )
  })

  it("updates a template with PUT and returns the saved template", async () => {
    vi.stubEnv("VITE_API_URL", "")
    const updated = {
      ...template,
      subject: "Updated subject",
      body: "<p>Updated {{inviter_name}}</p>",
      updated_at: "2026-12-21T03:00:00.000Z",
    }
    const fetchMock = vi.fn(async () => jsonResponse(updated))
    vi.stubGlobal("fetch", fetchMock)
    const input = {
      subject: "Updated subject",
      body: "<p>Updated {{inviter_name}}</p>",
    }

    await expect(updateEmailTemplate("invite", "en", input)).resolves.toEqual(
      updated,
    )
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/instance/email-templates/invite/en",
      expect.objectContaining({
        method: "PUT",
        body: JSON.stringify(input),
        credentials: "include",
      }),
    )
  })

  it("previews unsaved subject and body with POST and returns the rendered template", async () => {
    vi.stubEnv("VITE_API_URL", "")
    const rendered = {
      subject: "You are invited to Example workspace",
      body: "<p>Hi A &amp; B, join Example workspace.</p>",
    }
    const fetchMock = vi.fn(async () => jsonResponse(rendered))
    vi.stubGlobal("fetch", fetchMock)
    const input = {
      subject: "You are invited to {{workspace_name}}",
      body: "<p>Hi {{inviter_name}}, join {{workspace_name}}.</p>",
    }

    await expect(
      previewEmailTemplate("invite", "en", input),
    ).resolves.toEqual(rendered)
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/instance/email-templates/invite/en/preview",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify(input),
        credentials: "include",
      }),
    )
  })
})
