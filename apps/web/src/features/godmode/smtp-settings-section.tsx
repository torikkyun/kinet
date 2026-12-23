import { useEffect, useRef, useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
import type {
  SmtpSettings,
  SmtpSettingsUpdate,
} from "@/api/endpoints/instance"
import { getApiFieldErrors } from "@/api/field-errors"
import { ErrorAlert } from "@/components/error-alert"
import { PasswordInput } from "@/components/password-input"
import {
  AlertDialog,
  AlertDialogAction,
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
import { Skeleton } from "@/components/ui/skeleton"
import { Switch } from "@/components/ui/switch"

import {
  useSmtpSettings,
  useTestSmtp,
  useUpdateSmtpSettings,
} from "./hooks/use-smtp-settings"

const SUGGESTED_PORT = "587"

type SmtpForm = {
  host: string
  port: string
  username: string
  password: string
  fromAddress: string
  fromName: string
  useTls: boolean
}

const EMPTY_FORM: SmtpForm = {
  host: "",
  port: SUGGESTED_PORT,
  username: "",
  password: "",
  fromAddress: "",
  fromName: "",
  useTls: true,
}

function formFromSettings(settings: SmtpSettings): SmtpForm {
  return {
    host: settings.host,
    port: String(settings.port),
    username: settings.username ?? "",
    password: "",
    fromAddress: settings.from_address,
    fromName: settings.from_name,
    useTls: settings.use_tls,
  }
}

// The API asks for the password again when the host, port or TLS changed.
function hasPasswordReenterError(error: unknown): boolean {
  if (!(error instanceof ApiError) || error.code !== "VALIDATION_FAILED") return false
  const errors = error.params?.errors
  if (!Array.isArray(errors)) return false
  return errors.some(
    (entry) =>
      entry?.type === "password_required" &&
      Array.isArray(entry.loc) &&
      entry.loc.join(".") === "body.password",
  )
}

// The API keeps the stored password when the key is absent and clears it on
// an explicit null, so only include `password` when the admin changed it.
function formToBody(form: SmtpForm): SmtpSettingsUpdate {
  const username = form.username.trim()
  const body: SmtpSettingsUpdate = {
    host: form.host.trim(),
    port: Number(form.port),
    username: username === "" ? null : username,
    from_address: form.fromAddress.trim(),
    from_name: form.fromName,
    use_tls: form.useTls,
  }
  if (form.password !== "") body.password = form.password
  return body
}

export function SmtpSettingsSection() {
  const { t } = useTranslation()
  const settings = useSmtpSettings()
  const updateSettings = useUpdateSmtpSettings()
  const testSmtp = useTestSmtp()
  const [form, setForm] = useState<SmtpForm>(EMPTY_FORM)
  const [testTo, setTestTo] = useState("")
  const [removePasswordOpen, setRemovePasswordOpen] = useState(false)
  const loaded = useRef(false)
  const saveInFlight = useRef(false)
  const testInFlight = useRef(false)

  useEffect(() => {
    if (settings.data === undefined || loaded.current) return
    loaded.current = true
    setForm(settings.data === null ? EMPTY_FORM : formFromSettings(settings.data))
  }, [settings.data])

  if (settings.data === undefined) {
    if (settings.isError) {
      return (
        <div className="flex flex-col items-start gap-3">
          <ErrorAlert error={settings.error} />
          <Button variant="outline" onClick={() => void settings.refetch()}>
            {t("common.retry")}
          </Button>
        </div>
      )
    }
    return <Skeleton className="h-64 w-full" />
  }

  const saved = settings.data
  const configured = saved !== null
  const hasPassword = saved?.has_password ?? false
  const passwordReenterError = hasPasswordReenterError(updateSettings.error)
  const passwordReenterHint =
    saved !== null &&
    hasPassword &&
    form.password === "" &&
    (form.host.trim() !== saved.host ||
      Number(form.port) !== saved.port ||
      (saved.use_tls && !form.useTls))
  const fieldErrors = getApiFieldErrors(updateSettings.error)
  const validationFailed =
    updateSettings.error instanceof ApiError &&
    updateSettings.error.code === "VALIDATION_FAILED"
  const showSaveError =
    updateSettings.isError && (!validationFailed || fieldErrors.size === 0)
  const savedBody = saved ? formToBody(formFromSettings(saved)) : null
  const dirty =
    savedBody !== null &&
    JSON.stringify(formToBody(form)) !== JSON.stringify(savedBody)
  const portHint =
    form.port.trim() === "465"
      ? t("godEmail.smtp.tlsHint465")
      : t("godEmail.smtp.tlsHintOther")
  let passwordHint: string
  if (passwordReenterHint) {
    passwordHint = t("godEmail.smtp.passwordReenter")
  } else if (hasPassword) {
    passwordHint = t("godEmail.smtp.passwordSaved")
  } else {
    passwordHint = t("godEmail.smtp.passwordEmpty")
  }

  const testError = testSmtp.error
  const testErrorCode = testError instanceof ApiError ? testError.code : null
  const testSendFailed = testErrorCode === "SMTP_SEND_FAILED"
  const testNotConfigured = testErrorCode === "SMTP_NOT_CONFIGURED"
  const smtpErrorMessage =
    testError instanceof ApiError && typeof testError.params?.message === "string"
      ? testError.params.message
      : null

  function updateForm(patch: Partial<SmtpForm>) {
    setForm((current) => ({ ...current, ...patch }))
    updateSettings.reset()
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saveInFlight.current) return

    saveInFlight.current = true
    updateSettings.reset()
    try {
      const updated = await updateSettings.mutateAsync(formToBody(form))
      setForm(formFromSettings(updated))
      toast.success(t("godEmail.smtp.saved"))
      updateSettings.reset()
    } catch {
      // The mutation error is shown beside the field or above the buttons.
    } finally {
      saveInFlight.current = false
    }
  }

  async function removePassword() {
    if (saveInFlight.current || saved === null) return

    saveInFlight.current = true
    updateSettings.reset()
    try {
      await updateSettings.mutateAsync({
        ...formToBody(formFromSettings(saved)),
        password: null,
      })
      setForm((current) => ({ ...current, password: "" }))
      setRemovePasswordOpen(false)
      toast.success(t("godEmail.smtp.passwordRemoved"))
    } catch {
      // The mutation error is shown inside the confirmation dialog.
    } finally {
      saveInFlight.current = false
    }
  }

  async function sendTest() {
    if (testInFlight.current) return

    testInFlight.current = true
    testSmtp.reset()
    try {
      const recipient = testTo.trim()
      await testSmtp.mutateAsync({ to: recipient === "" ? null : recipient })
      toast.success(t("godEmail.smtp.test.sent"))
    } catch {
      // The mutation error is shown below the test button.
    } finally {
      testInFlight.current = false
    }
  }

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>{t("godEmail.smtp.title")}</CardTitle>
          <CardDescription>{t("godEmail.smtp.cardDescription")}</CardDescription>
        </CardHeader>
        <CardContent>
          {!configured && (
            <p className="mb-4 text-sm text-muted-foreground">
              {t("godEmail.smtp.notConfigured")}
            </p>
          )}
          <form onSubmit={submit} autoComplete="off">
            <FieldGroup>
              <div className="grid gap-5 sm:grid-cols-3">
                <Field
                  className="sm:col-span-2"
                  data-invalid={fieldErrors.has("host") || undefined}
                >
                  <FieldLabel htmlFor="smtp-host">
                    {t("godEmail.smtp.host")}
                  </FieldLabel>
                  <Input
                    id="smtp-host"
                    name="host"
                    type="text"
                    autoComplete="off"
                    maxLength={255}
                    value={form.host}
                    aria-invalid={fieldErrors.has("host") || undefined}
                    aria-describedby={fieldErrors.has("host") ? "smtp-host-error" : undefined}
                    onChange={(event) => updateForm({ host: event.target.value })}
                  />
                  {fieldErrors.has("host") && (
                    <FieldError id="smtp-host-error">{t("errors.VALIDATION_FAILED")}</FieldError>
                  )}
                </Field>
                <Field data-invalid={fieldErrors.has("port") || undefined}>
                  <FieldLabel htmlFor="smtp-port">
                    {t("godEmail.smtp.port")}
                  </FieldLabel>
                  <Input
                    id="smtp-port"
                    name="port"
                    type="number"
                    inputMode="numeric"
                    min={1}
                    max={65535}
                    value={form.port}
                    aria-invalid={fieldErrors.has("port") || undefined}
                    aria-describedby={fieldErrors.has("port") ? "smtp-port-error" : undefined}
                    onChange={(event) => updateForm({ port: event.target.value })}
                  />
                  {fieldErrors.has("port") && (
                    <FieldError id="smtp-port-error">{t("errors.VALIDATION_FAILED")}</FieldError>
                  )}
                </Field>
              </div>
              <Field data-invalid={fieldErrors.has("username") || undefined}>
                <FieldLabel htmlFor="smtp-username">
                  {t("godEmail.smtp.username")}
                </FieldLabel>
                <Input
                  id="smtp-username"
                  name="username"
                  type="text"
                  autoComplete="off"
                  value={form.username}
                  aria-invalid={fieldErrors.has("username") || undefined}
                  aria-describedby={fieldErrors.has("username") ? "smtp-username-error" : undefined}
                  onChange={(event) => updateForm({ username: event.target.value })}
                />
                {fieldErrors.has("username") && (
                  <FieldError id="smtp-username-error">{t("errors.VALIDATION_FAILED")}</FieldError>
                )}
              </Field>
              <Field data-invalid={fieldErrors.has("password") || undefined}>
                <FieldLabel htmlFor="smtp-password">
                  {t("godEmail.smtp.password")}
                </FieldLabel>
                <div className="flex min-w-0 flex-col gap-2 sm:flex-row sm:items-center">
                  <PasswordInput
                    id="smtp-password"
                    name="password"
                    autoComplete="new-password"
                    placeholder={
                      hasPassword
                        ? t("godEmail.smtp.passwordKeepPlaceholder")
                        : t("godEmail.smtp.passwordPlaceholder")
                    }
                    value={form.password}
                    aria-invalid={fieldErrors.has("password") || undefined}
                    aria-describedby={fieldErrors.has("password") ? "smtp-password-error" : undefined}
                    onValueChange={(value) => updateForm({ password: value })}
                  />
                  {hasPassword && (
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => {
                        updateSettings.reset()
                        setRemovePasswordOpen(true)
                      }}
                    >
                      {t("godEmail.smtp.removePassword")}
                    </Button>
                  )}
                </div>
                {/* The error below replaces the hint: "leave blank to keep it" is wrong there. */}
                {!passwordReenterError && <FieldDescription>{passwordHint}</FieldDescription>}
                {fieldErrors.has("password") && (
                  <FieldError id="smtp-password-error">
                    {passwordReenterError
                      ? t("godEmail.smtp.passwordReenter")
                      : t("errors.VALIDATION_FAILED")}
                  </FieldError>
                )}
              </Field>
              <div className="grid gap-5 sm:grid-cols-2">
                <Field
                  data-invalid={fieldErrors.has("from_address") || undefined}
                >
                  <FieldLabel htmlFor="smtp-from-address">
                    {t("godEmail.smtp.fromAddress")}
                  </FieldLabel>
                  <Input
                    id="smtp-from-address"
                    name="from_address"
                    type="email"
                    autoComplete="off"
                    value={form.fromAddress}
                    aria-invalid={fieldErrors.has("from_address") || undefined}
                    aria-describedby={fieldErrors.has("from_address") ? "smtp-from-address-error" : undefined}
                    onChange={(event) =>
                      updateForm({ fromAddress: event.target.value })
                    }
                  />
                  {fieldErrors.has("from_address") && (
                    <FieldError id="smtp-from-address-error">{t("errors.VALIDATION_FAILED")}</FieldError>
                  )}
                </Field>
                <Field data-invalid={fieldErrors.has("from_name") || undefined}>
                  <FieldLabel htmlFor="smtp-from-name">
                    {t("godEmail.smtp.fromName")}
                  </FieldLabel>
                  <Input
                    id="smtp-from-name"
                    name="from_name"
                    type="text"
                    autoComplete="off"
                    maxLength={200}
                    value={form.fromName}
                    aria-invalid={fieldErrors.has("from_name") || undefined}
                    aria-describedby={fieldErrors.has("from_name") ? "smtp-from-name-error" : undefined}
                    onChange={(event) => updateForm({ fromName: event.target.value })}
                  />
                  <FieldDescription>
                    {t("godEmail.smtp.fromNameHint")}
                  </FieldDescription>
                  {fieldErrors.has("from_name") && (
                    <FieldError id="smtp-from-name-error">{t("errors.VALIDATION_FAILED")}</FieldError>
                  )}
                </Field>
              </div>
              <Field data-invalid={fieldErrors.has("use_tls") || undefined}>
                <Field orientation="horizontal">
                  <FieldLabel htmlFor="smtp-use-tls">
                    {t("godEmail.smtp.useTls")}
                  </FieldLabel>
                  <Switch
                    id="smtp-use-tls"
                    aria-describedby={fieldErrors.has("use_tls") ? "smtp-use-tls-error" : undefined}
                    checked={form.useTls}
                    onCheckedChange={(checked) => updateForm({ useTls: checked })}
                  />
                </Field>
                <FieldDescription>{portHint}</FieldDescription>
                {fieldErrors.has("use_tls") && (
                  <FieldError id="smtp-use-tls-error">{t("errors.VALIDATION_FAILED")}</FieldError>
                )}
              </Field>
              {showSaveError && <ErrorAlert error={updateSettings.error} />}
              <div className="flex flex-wrap gap-2">
                <Button
                  type="submit"
                  disabled={updateSettings.isPending || (configured && !dirty)}
                >
                  {updateSettings.isPending
                    ? t("godEmail.smtp.saving")
                    : t("godEmail.smtp.save")}
                </Button>
              </div>
            </FieldGroup>
          </form>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{t("godEmail.smtp.test.title")}</CardTitle>
          <CardDescription>
            {t("godEmail.smtp.test.cardDescription")}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="smtp-test-to">
                {t("godEmail.smtp.test.to")}
              </FieldLabel>
              <Input
                id="smtp-test-to"
                name="test_to"
                type="email"
                autoComplete="off"
                value={testTo}
                onChange={(event) => {
                  setTestTo(event.target.value)
                  testSmtp.reset()
                }}
              />
              <FieldDescription>
                {t("godEmail.smtp.test.toHint")}
              </FieldDescription>
            </Field>
            {configured && dirty && (
              <p className="text-sm text-muted-foreground">
                {t("godEmail.smtp.test.unsaved")}
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={testSmtp.isPending}
                onClick={() => void sendTest()}
              >
                {testSmtp.isPending
                  ? t("godEmail.smtp.test.sending")
                  : t("godEmail.smtp.test.send")}
              </Button>
            </div>
            {testSendFailed && (
              <ErrorAlert
                error={testError}
                hint={smtpErrorMessage ?? t("errors.SMTP_SEND_FAILED")}
              />
            )}
            {testNotConfigured && (
              <ErrorAlert
                error={testError}
                hint={t("godEmail.smtp.test.notConfigured")}
              />
            )}
            {testSmtp.isError && !testSendFailed && !testNotConfigured && (
              <ErrorAlert error={testError} />
            )}
          </FieldGroup>
        </CardContent>
      </Card>
      <AlertDialog
        open={removePasswordOpen}
        onOpenChange={(open) => {
          if (!open && !updateSettings.isPending) setRemovePasswordOpen(false)
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {t("godEmail.smtp.removePasswordTitle")}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {t("godEmail.smtp.removePasswordDescription")}
            </AlertDialogDescription>
          </AlertDialogHeader>
          {updateSettings.isError && (
            <div className="my-4">
              <ErrorAlert error={updateSettings.error} />
            </div>
          )}
          <AlertDialogFooter className="mt-4">
            <AlertDialogCancel disabled={updateSettings.isPending}>
              {t("godEmail.smtp.cancel")}
            </AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              disabled={updateSettings.isPending}
              onClick={() => void removePassword()}
            >
              {updateSettings.isPending
                ? t("godEmail.smtp.removing")
                : t("godEmail.smtp.removePasswordConfirm")}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
