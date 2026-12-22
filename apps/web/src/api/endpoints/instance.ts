import { api } from "@/api/client"
import type { components } from "@/api/schema.gen"

export type InstanceSettings = components["schemas"]["InstanceSettingsRead"]
export type InstanceSettingsUpdate = components["schemas"]["InstanceSettingsUpdate"]

export function getInstanceSettings(): Promise<InstanceSettings> {
  return api<InstanceSettings>("/instance/settings")
}

export function updateInstanceSettings(
  input: InstanceSettingsUpdate,
): Promise<InstanceSettings> {
  return api<InstanceSettings>("/instance/settings", {
    method: "PATCH",
    body: JSON.stringify(input),
  })
}

export type SmtpSettings = components["schemas"]["SmtpSettingsRead"]
export type SmtpSettingsUpdate = components["schemas"]["SmtpSettingsUpdate"]
export type SmtpTestRequest = components["schemas"]["SmtpTestRequest"]

// The API returns null until the instance has been configured for the first time.
export function getSmtpSettings(): Promise<SmtpSettings | null> {
  return api<SmtpSettings | null>("/instance/smtp")
}

export function updateSmtpSettings(
  input: SmtpSettingsUpdate,
): Promise<SmtpSettings> {
  return api<SmtpSettings>("/instance/smtp", {
    method: "PUT",
    body: JSON.stringify(input),
  })
}

export function testSmtp(input: SmtpTestRequest): Promise<void> {
  return api<void>("/instance/smtp/test", {
    method: "POST",
    body: JSON.stringify(input),
  })
}

export type FailedEmail = components["schemas"]["FailedEmailRead"]
export type FailedEmailList = components["schemas"]["FailedEmailList"]

export function listFailedEmails(cursor: string | null): Promise<FailedEmailList> {
  const params = new URLSearchParams({ limit: "50" })
  if (cursor) params.set("cursor", cursor)
  return api<FailedEmailList>(`/instance/failed-emails?${params.toString()}`)
}

export function retryFailedEmail(failedEmailId: string): Promise<FailedEmail> {
  return api<FailedEmail>(
    `/instance/failed-emails/${encodeURIComponent(failedEmailId)}/retry`,
    { method: "POST" },
  )
}

export type EmailTemplate = components["schemas"]["EmailTemplateRead"]
export type EmailTemplateKey = EmailTemplate["key"]
export type EmailTemplateLocale = EmailTemplate["locale"]
export type EmailTemplateList = components["schemas"]["EmailTemplateList"]
export type EmailTemplateUpdate = components["schemas"]["EmailTemplateUpdate"]
export type EmailTemplatePreviewRequest =
  components["schemas"]["EmailTemplatePreviewRequest"]
export type EmailTemplatePreview = components["schemas"]["EmailTemplatePreview"]

export function listEmailTemplates(
  cursor: string | null,
): Promise<EmailTemplateList> {
  const params = new URLSearchParams({ limit: "50" })
  if (cursor) params.set("cursor", cursor)
  return api<EmailTemplateList>(
    `/instance/email-templates?${params.toString()}`,
  )
}

export function updateEmailTemplate(
  key: EmailTemplateKey,
  locale: EmailTemplateLocale,
  input: EmailTemplateUpdate,
): Promise<EmailTemplate> {
  return api<EmailTemplate>(
    `/instance/email-templates/${encodeURIComponent(key)}/${encodeURIComponent(locale)}`,
    {
      method: "PUT",
      body: JSON.stringify(input),
    },
  )
}

export function previewEmailTemplate(
  key: EmailTemplateKey,
  locale: EmailTemplateLocale,
  input: EmailTemplatePreviewRequest,
): Promise<EmailTemplatePreview> {
  return api<EmailTemplatePreview>(
    `/instance/email-templates/${encodeURIComponent(key)}/${encodeURIComponent(locale)}/preview`,
    {
      method: "POST",
      body: JSON.stringify(input),
    },
  )
}
