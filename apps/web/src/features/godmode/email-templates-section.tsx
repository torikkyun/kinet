import {
  useEffect,
  useRef,
  useState,
  type ClipboardEvent,
  type FormEvent,
  type KeyboardEvent,
} from "react"
import type { TFunction } from "i18next"
import { useBlocker } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
import type {
  EmailTemplateKey,
  EmailTemplateLocale,
} from "@/api/endpoints/instance"
import { getApiFieldErrors } from "@/api/field-errors"
import { ErrorAlert } from "@/components/error-alert"
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Textarea } from "@/components/ui/textarea"

import {
  useEmailTemplates,
  usePreviewEmailTemplate,
  useUpdateEmailTemplate,
} from "./hooks/use-email-templates"

type TemplateField = "subject" | "body"

type TemplateDraft = {
  id: string
  subject: string
  body: string
}

type DiscardIntent = {
  type: "select"
  templateKey: EmailTemplateKey
  templateLocale: EmailTemplateLocale
}

const TEMPLATE_KEYS: readonly EmailTemplateKey[] = ["invite", "password_reset"]
const TEMPLATE_LOCALES: readonly EmailTemplateLocale[] = ["vi", "en"]

// Mirrors _VARIABLES in apps/api/src/modules/instance/email.py.
const TEMPLATE_VARIABLES: Record<EmailTemplateKey, readonly string[]> = {
  invite: ["inviter_name", "workspace_name", "activation_url", "expires_at"],
  password_reset: ["user_name", "reset_url", "expires_at"],
}

function isTemplateKey(value: unknown): value is EmailTemplateKey {
  return value === "invite" || value === "password_reset"
}

function isTemplateLocale(value: unknown): value is EmailTemplateLocale {
  return value === "vi" || value === "en"
}

function variableErrorHint(error: unknown, t: TFunction): string | undefined {
  if (!(error instanceof ApiError) || error.code !== "TEMPLATE_VARIABLE_UNKNOWN") {
    return undefined
  }
  const variables = Array.isArray(error.params?.variables)
    ? error.params.variables.filter(
        (value): value is string => typeof value === "string",
      )
    : []
  const unknown = variables.filter((name) => name !== "malformed")
  const malformed = variables.includes("malformed")
  const parts: string[] = []
  if (unknown.length > 0) {
    parts.push(
      t("godEmail.templates.unknownVariables", {
        names: unknown.map((name) => `{{${name}}}`).join(", "),
      }),
    )
  }
  if (malformed) {
    parts.push(t("godEmail.templates.malformed", { open: "{{", close: "}}" }))
  }
  return parts.length > 0 ? parts.join(" ") : t("errors.TEMPLATE_VARIABLE_UNKNOWN")
}

export function EmailTemplatesSection() {
  const { t, i18n } = useTranslation()
  const templatesQuery = useEmailTemplates()
  const saveTemplate = useUpdateEmailTemplate()
  const previewTemplate = usePreviewEmailTemplate()
  const [templateKey, setTemplateKey] = useState<EmailTemplateKey>("invite")
  const [localeChoice, setLocaleChoice] = useState<EmailTemplateLocale | null>(
    null,
  )
  // Follow the UI language until the admin picks a template locale explicitly.
  const templateLocale: EmailTemplateLocale =
    localeChoice ?? (i18n.language === "en" ? "en" : "vi")
  const [draft, setDraft] = useState<TemplateDraft | null>(null)
  const [discardIntent, setDiscardIntent] = useState<DiscardIntent | null>(null)
  const [pendingCaret, setPendingCaret] = useState<{
    field: TemplateField
    position: number
  } | null>(null)
  const subjectRef = useRef<HTMLInputElement>(null)
  const bodyRef = useRef<HTMLTextAreaElement>(null)
  const lastFocusedField = useRef<TemplateField | null>(null)
  const saveInFlight = useRef(false)
  const previewInFlight = useRef(false)

  const templates =
    templatesQuery.data?.pages.flatMap((page) => page.items) ?? []
  const currentId = `${templateKey}:${templateLocale}`
  const base = templates.find(
    (item) => item.key === templateKey && item.locale === templateLocale,
  )
  const draftMatches = draft !== null && draft.id === currentId
  let current: TemplateDraft | null = null
  if (draftMatches) {
    current = draft
  } else if (base) {
    current = { id: currentId, subject: base.subject, body: base.body }
  }
  const dirty =
    draftMatches &&
    (base === undefined ||
      draft.subject !== base.subject ||
      draft.body !== base.body)

  const blocker = useBlocker({
    shouldBlockFn: ({ current: currentLocation, next }) =>
      dirty && currentLocation.pathname !== next.pathname,
    enableBeforeUnload: dirty,
    withResolver: true,
  })
  const showDiscardDialog = blocker.status === "blocked" || discardIntent !== null

  useEffect(() => {
    if (!pendingCaret) return
    const target =
      pendingCaret.field === "subject" ? subjectRef.current : bodyRef.current
    if (target) {
      target.focus()
      target.setSelectionRange(pendingCaret.position, pendingCaret.position)
    }
    setPendingCaret(null)
  }, [pendingCaret])

  if (templatesQuery.data === undefined) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>{t("godEmail.templates.title")}</CardTitle>
          <CardDescription>
            {t("godEmail.templates.cardDescription")}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {templatesQuery.isError ? (
            <div className="flex flex-col items-start gap-3">
              <ErrorAlert error={templatesQuery.error} />
              <Button variant="outline" onClick={() => void templatesQuery.refetch()}>
                {t("common.retry")}
              </Button>
            </div>
          ) : (
            <Skeleton className="h-64 w-full" />
          )}
        </CardContent>
      </Card>
    )
  }

  const saveFieldErrors = getApiFieldErrors(saveTemplate.error)
  const previewFieldErrors = getApiFieldErrors(previewTemplate.error)
  const fieldErrors = new Set([...saveFieldErrors, ...previewFieldErrors])
  const saveValidationFailed =
    saveTemplate.error instanceof ApiError &&
    saveTemplate.error.code === "VALIDATION_FAILED"
  const previewValidationFailed =
    previewTemplate.error instanceof ApiError &&
    previewTemplate.error.code === "VALIDATION_FAILED"
  const showSaveError =
    saveTemplate.isError &&
    (!saveValidationFailed || saveFieldErrors.size === 0)
  const showPreviewError =
    previewTemplate.isError &&
    (!previewValidationFailed || previewFieldErrors.size === 0)

  const keyItems = TEMPLATE_KEYS.map((key) => ({
    value: key,
    label: t(`godEmail.templates.keys.${key}`),
  }))
  const localeItems = TEMPLATE_LOCALES.map((locale) => ({
    value: locale,
    label: t(`language.${locale}`),
  }))

  function updateDraft(field: TemplateField, value: string) {
    if (localeChoice === null) setLocaleChoice(templateLocale)
    setDraft((previous) => {
      const seed =
        previous && previous.id === currentId
          ? previous
          : {
              id: currentId,
              subject: base?.subject ?? "",
              body: base?.body ?? "",
            }
      return { ...seed, [field]: value }
    })
    saveTemplate.reset()
    previewTemplate.reset()
  }

  function applySelection(
    nextKey: EmailTemplateKey,
    nextLocale: EmailTemplateLocale,
  ) {
    setTemplateKey(nextKey)
    setLocaleChoice(nextLocale)
    setDraft(null)
    saveTemplate.reset()
    previewTemplate.reset()
  }

  function selectTemplate(
    nextKey: EmailTemplateKey,
    nextLocale: EmailTemplateLocale,
  ) {
    if (nextKey === templateKey && nextLocale === templateLocale) return
    if (dirty) {
      setDiscardIntent({
        type: "select",
        templateKey: nextKey,
        templateLocale: nextLocale,
      })
      return
    }
    applySelection(nextKey, nextLocale)
  }

  function cancelDiscard() {
    setDiscardIntent(null)
    if (blocker.status === "blocked") blocker.reset?.()
  }

  function discardAndContinue() {
    const intent = discardIntent
    setDraft(null)
    saveTemplate.reset()
    previewTemplate.reset()
    setDiscardIntent(null)
    if (intent?.type === "select") {
      setTemplateKey(intent.templateKey)
      setLocaleChoice(intent.templateLocale)
    } else if (blocker.status === "blocked") {
      blocker.proceed?.()
    }
  }

  function insertVariable(name: string) {
    const field = lastFocusedField.current ?? "subject"
    const target = field === "subject" ? subjectRef.current : bodyRef.current
    const text =
      field === "subject" ? (current?.subject ?? "") : (current?.body ?? "")
    const hasTarget = lastFocusedField.current !== null && target !== null
    const start = hasTarget ? (target.selectionStart ?? text.length) : text.length
    const end = hasTarget ? (target.selectionEnd ?? text.length) : text.length
    const token = `{{${name}}}`
    updateDraft(field, text.slice(0, start) + token + text.slice(end))
    setPendingCaret({ field, position: start + token.length })
  }

  function handleSubjectKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter") event.preventDefault()
  }

  function handleSubjectPaste(event: ClipboardEvent<HTMLInputElement>) {
    const clipboard = event.clipboardData
    if (!clipboard) return
    event.preventDefault()
    const cleaned = clipboard.getData("text").replace(/[\r\n]/g, "")
    const value = current?.subject ?? ""
    const target = event.currentTarget
    const start = target.selectionStart ?? value.length
    const end = target.selectionEnd ?? value.length
    updateDraft(
      "subject",
      value.slice(0, start) + cleaned + value.slice(end),
    )
    setPendingCaret({ field: "subject", position: start + cleaned.length })
  }

  async function preview() {
    if (previewInFlight.current || !current) return

    previewInFlight.current = true
    previewTemplate.reset()
    try {
      await previewTemplate.mutateAsync({
        key: templateKey,
        locale: templateLocale,
        input: { subject: current.subject, body: current.body },
      })
    } catch {
      // The mutation error is shown below the actions.
    } finally {
      previewInFlight.current = false
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saveInFlight.current || !dirty || !current) return

    saveInFlight.current = true
    saveTemplate.reset()
    try {
      await saveTemplate.mutateAsync({
        key: templateKey,
        locale: templateLocale,
        input: { subject: current.subject, body: current.body },
      })
      setDraft(null)
      previewTemplate.reset()
      toast.success(t("godEmail.templates.saved"))
      saveTemplate.reset()
    } catch {
      // The mutation error is shown beside the fields or above the actions.
    } finally {
      saveInFlight.current = false
    }
  }

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>{t("godEmail.templates.title")}</CardTitle>
          <CardDescription>
            {t("godEmail.templates.cardDescription")}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={save} autoComplete="off">
            <FieldGroup>
              <div className="grid gap-5 sm:grid-cols-2">
                <Field>
                  <FieldLabel htmlFor="email-template-key">
                    {t("godEmail.templates.key")}
                  </FieldLabel>
                  <Select
                    items={keyItems}
                    value={templateKey}
                    onValueChange={(next) => {
                      if (isTemplateKey(next)) {
                        selectTemplate(next, templateLocale)
                      }
                    }}
                  >
                    <SelectTrigger id="email-template-key" className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectGroup>
                        {keyItems.map((item) => (
                          <SelectItem key={item.value} value={item.value}>
                            {item.label}
                          </SelectItem>
                        ))}
                      </SelectGroup>
                    </SelectContent>
                  </Select>
                </Field>
                <Field>
                  <FieldLabel htmlFor="email-template-locale">
                    {t("godEmail.templates.locale")}
                  </FieldLabel>
                  <Select
                    items={localeItems}
                    value={templateLocale}
                    onValueChange={(next) => {
                      if (isTemplateLocale(next)) {
                        selectTemplate(templateKey, next)
                      }
                    }}
                  >
                    <SelectTrigger id="email-template-locale" className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectGroup>
                        {localeItems.map((item) => (
                          <SelectItem key={item.value} value={item.value}>
                            {item.label}
                          </SelectItem>
                        ))}
                      </SelectGroup>
                    </SelectContent>
                  </Select>
                </Field>
              </div>
              {!current ? (
                <p className="text-sm text-muted-foreground">
                  {t("godEmail.templates.missing")}
                </p>
              ) : (
                <>
                  <Field
                    data-invalid={fieldErrors.has("subject") || undefined}
                  >
                    <FieldLabel htmlFor="email-template-subject">
                      {t("godEmail.templates.subject")}
                    </FieldLabel>
                    <Input
                      id="email-template-subject"
                      name="subject"
                      type="text"
                      autoComplete="off"
                      maxLength={300}
                      ref={subjectRef}
                      value={current.subject}
                      aria-invalid={fieldErrors.has("subject") || undefined}
                      aria-describedby={fieldErrors.has("subject") ? "email-template-subject-error" : undefined}
                      onFocus={() => {
                        lastFocusedField.current = "subject"
                      }}
                      onKeyDown={handleSubjectKeyDown}
                      onPaste={handleSubjectPaste}
                      onChange={(event) =>
                        updateDraft(
                          "subject",
                          event.target.value.replace(/[\r\n]/g, ""),
                        )
                      }
                    />
                    <FieldDescription>
                      {t("godEmail.templates.subjectHint")}
                    </FieldDescription>
                    {fieldErrors.has("subject") && (
                      <FieldError id="email-template-subject-error">{t("errors.VALIDATION_FAILED")}</FieldError>
                    )}
                  </Field>
                  <Field data-invalid={fieldErrors.has("body") || undefined}>
                    <FieldLabel htmlFor="email-template-body">
                      {t("godEmail.templates.body")}
                    </FieldLabel>
                    <Textarea
                      id="email-template-body"
                      name="body"
                      ref={bodyRef}
                      maxLength={50000}
                      value={current.body}
                      aria-invalid={fieldErrors.has("body") || undefined}
                      aria-describedby={fieldErrors.has("body") ? "email-template-body-error" : undefined}
                      className="min-h-48 font-mono"
                      onFocus={() => {
                        lastFocusedField.current = "body"
                      }}
                      onChange={(event) =>
                        updateDraft("body", event.target.value)
                      }
                    />
                    {fieldErrors.has("body") && (
                      <FieldError id="email-template-body-error">{t("errors.VALIDATION_FAILED")}</FieldError>
                    )}
                  </Field>
                  <div className="flex min-w-0 flex-col gap-2">
                    <span className="text-sm font-medium">
                      {t("godEmail.templates.variables")}
                    </span>
                    <div className="flex flex-wrap gap-2">
                      {TEMPLATE_VARIABLES[templateKey].map((name) => (
                        <Button
                          key={name}
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => insertVariable(name)}
                        >
                          {`{{${name}}}`}
                        </Button>
                      ))}
                    </div>
                  </div>
                  {showPreviewError && (
                    <ErrorAlert
                      error={previewTemplate.error}
                      hint={variableErrorHint(previewTemplate.error, t)}
                    />
                  )}
                  {showSaveError && (
                    <ErrorAlert
                      error={saveTemplate.error}
                      hint={variableErrorHint(saveTemplate.error, t)}
                    />
                  )}
                  <div className="flex flex-wrap gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      disabled={previewTemplate.isPending}
                      onClick={() => void preview()}
                    >
                      {previewTemplate.isPending
                        ? t("godEmail.templates.previewing")
                        : t("godEmail.templates.preview")}
                    </Button>
                    <Button
                      type="submit"
                      disabled={saveTemplate.isPending || !dirty}
                    >
                      {saveTemplate.isPending
                        ? t("godEmail.templates.saving")
                        : t("godEmail.templates.save")}
                    </Button>
                  </div>
                  {previewTemplate.data && (
                    <section
                      aria-label={t("godEmail.templates.previewTitle")}
                      className="flex min-w-0 flex-col gap-3 rounded-lg border p-4"
                    >
                      <h3 className="text-sm font-medium">
                        {t("godEmail.templates.previewTitle")}
                      </h3>
                      <div className="flex min-w-0 flex-col gap-1">
                        <span className="text-xs text-muted-foreground">
                          {t("godEmail.templates.previewSubject")}
                        </span>
                        <p className="break-words">
                          {previewTemplate.data.subject}
                        </p>
                      </div>
                      <div className="flex min-w-0 flex-col gap-1">
                        <span className="text-xs text-muted-foreground">
                          {t("godEmail.templates.previewBody")}
                        </span>
                        <iframe
                          sandbox=""
                          srcDoc={previewTemplate.data.body}
                          title={t("godEmail.templates.previewIframeTitle")}
                          className="h-64 w-full rounded-lg border bg-white"
                        />
                      </div>
                    </section>
                  )}
                </>
              )}
            </FieldGroup>
          </form>
        </CardContent>
      </Card>
      <AlertDialog
        open={showDiscardDialog}
        onOpenChange={(open) => {
          if (!open) cancelDiscard()
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {t("godEmail.templates.discardTitle")}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {t("godEmail.templates.discardDescription")}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel onClick={cancelDiscard}>
              {t("godEmail.templates.stay")}
            </AlertDialogCancel>
            <Button variant="destructive" onClick={discardAndContinue}>
              {t("godEmail.templates.discardChanges")}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
