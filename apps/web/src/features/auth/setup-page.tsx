import { useEffect, useRef, useState, type FormEvent } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
import { getApiFieldErrors } from "@/api/field-errors"
import { queryKeys } from "@/api/query-keys"
import { Button } from "@/components/ui/button"
import { PasswordInput } from "@/components/password-input"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { LocaleSelect } from "@/components/locale-select"
import { useSetupStatus } from "@/hooks/use-setup-status"
import { getStoredLanguage, setLanguage, type Language } from "@/lib/i18n"
import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH } from "@/lib/password"
import { AuthCard } from "@/features/auth/components/auth-card"
import { AuthLoading } from "@/features/auth/components/auth-loading"
import { ErrorAlert } from "@/components/error-alert"
import { useCreateSetup } from "@/features/auth/hooks/use-auth-actions"

export function SetupPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const setupStatus = useSetupStatus()
  const createSetup = useCreateSetup()
  const [name, setName] = useState("")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [locale, setLocale] = useState<Language>(getStoredLanguage)
  const [token, setToken] = useState("")
  const tokenRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (setupStatus.data?.closed) void navigate({ to: "/login", replace: true })
  }, [setupStatus.data?.closed, navigate])

  useEffect(() => {
    if (createSetup.error instanceof ApiError && createSetup.error.code === "SETUP_CLOSED") {
      // S9: cache cũ nói instance còn mở sẽ đẩy ngược về /setup; đánh dấu đã đóng
      // để effect phía trên chuyển sang /login.
      queryClient.setQueryData(queryKeys.setup, {
        closed: true,
        requires_token: false,
      })
    }
  }, [createSetup.error, queryClient])

  if (setupStatus.isPending) return <AuthLoading />

  if (setupStatus.isError) {
    return (
      <AuthCard title={t("setup.title")} description={t("setup.description")}>
        <ErrorAlert error={setupStatus.error} />
        <Button variant="outline" onClick={() => void setupStatus.refetch()}>
          {t("common.retry")}
        </Button>
      </AuthCard>
    )
  }

  if (setupStatus.data.closed) return <AuthLoading />

  const requiresToken = setupStatus.data.requires_token
  const fieldErrors = getApiFieldErrors(createSetup.error)
  const hasFieldError = (name: string) => fieldErrors.has(name)
  const hasVisibleFieldErrors = [
    "name",
    "email",
    "password",
    "locale",
    ...(requiresToken ? ["token"] : []),
  ].some(hasFieldError)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    createSetup.reset()

    try {
      await createSetup.mutateAsync({
        name,
        email,
        password,
        locale,
        token: token.trim() || null,
      })
      await navigate({ to: "/" })
    } catch (error) {
      // R9: mã thiết lập sai thì focus ô mã, lỗi khác đưa focus về nút gửi.
      if (error instanceof ApiError && error.code === "SETUP_TOKEN_INVALID") {
        tokenRef.current?.focus()
      } else {
        // Nút còn disabled tới lần render kế tiếp nên chờ một frame mới focus được.
        requestAnimationFrame(() =>
          form.querySelector<HTMLButtonElement>('button[type="submit"]')?.focus()
        )
      }
    }
  }

  const tokenHint =
    createSetup.error instanceof ApiError && createSetup.error.code === "SETUP_TOKEN_INVALID"
      ? t("setup.tokenInvalidHint")
      : undefined

  return (
    <AuthCard title={t("setup.title")} description={t("setup.description")}>
      <form onSubmit={handleSubmit}>
        <FieldGroup>
          <Field data-invalid={hasFieldError("name") || undefined}>
            <FieldLabel htmlFor="name">{t("setup.name")}</FieldLabel>
            <Input
              id="name"
              name="name"
              autoComplete="name"
              pattern=".*\S.*"
              value={name}
              onChange={(event) => {
                setName(event.target.value)
                createSetup.reset()
              }}
              aria-invalid={hasFieldError("name") || undefined}
              aria-describedby={hasFieldError("name") ? "setup-name-error" : undefined}
              required
            />
            {hasFieldError("name") && (
              <FieldError id="setup-name-error">{t("errors.VALIDATION_FAILED")}</FieldError>
            )}
          </Field>
          <Field data-invalid={hasFieldError("email") || undefined}>
            <FieldLabel htmlFor="email">{t("setup.email")}</FieldLabel>
            <Input
              id="email"
              name="email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(event) => {
                setEmail(event.target.value)
                createSetup.reset()
              }}
              aria-invalid={hasFieldError("email") || undefined}
              aria-describedby={hasFieldError("email") ? "setup-email-error" : undefined}
              required
            />
            {hasFieldError("email") && (
              <FieldError id="setup-email-error">{t("errors.VALIDATION_FAILED")}</FieldError>
            )}
          </Field>
          <Field data-invalid={hasFieldError("password") || undefined}>
            <FieldLabel htmlFor="password">{t("setup.password")}</FieldLabel>
            <PasswordInput
              id="password"
              name="password"
              autoComplete="new-password"
              minLength={PASSWORD_MIN_LENGTH}
              maxLength={PASSWORD_MAX_LENGTH}
              value={password}
              onValueChange={(value) => {
                setPassword(value)
                createSetup.reset()
              }}
              aria-invalid={hasFieldError("password") || undefined}
              aria-describedby={
                hasFieldError("password") ? "setup-password-hint setup-password-error" : "setup-password-hint"
              }
              required
            />
            <FieldDescription id="setup-password-hint">{t("auth.passwordHint")}</FieldDescription>
            {hasFieldError("password") && (
              <FieldError id="setup-password-error">{t("errors.VALIDATION_FAILED")}</FieldError>
            )}
          </Field>
          <Field data-invalid={hasFieldError("locale") || undefined}>
            <FieldLabel htmlFor="locale">{t("setup.locale")}</FieldLabel>
            <LocaleSelect
              id="locale"
              value={locale}
              ariaInvalid={hasFieldError("locale")}
              ariaDescribedBy={hasFieldError("locale") ? "setup-locale-error" : undefined}
              onValueChange={(next) => {
                setLocale(next)
                setLanguage(next)
                createSetup.reset()
              }}
            />
            {hasFieldError("locale") && (
              <FieldError id="setup-locale-error">{t("errors.VALIDATION_FAILED")}</FieldError>
            )}
          </Field>
          {requiresToken && (
            <Field data-invalid={hasFieldError("token") || undefined}>
              <FieldLabel htmlFor="token">{t("setup.token")}</FieldLabel>
              <Input
                id="token"
                name="token"
                ref={tokenRef}
                autoComplete="off"
                value={token}
                aria-invalid={hasFieldError("token") || undefined}
                aria-describedby={
                  hasFieldError("token") ? "setup-token-hint setup-token-error" : "setup-token-hint"
                }
                onChange={(event) => {
                  setToken(event.target.value)
                  createSetup.reset()
                }}
                required
              />
              <FieldDescription id="setup-token-hint">{t("setup.tokenHint")}</FieldDescription>
              {hasFieldError("token") && (
                <FieldError id="setup-token-error">{t("errors.VALIDATION_FAILED")}</FieldError>
              )}
            </Field>
          )}
          {createSetup.isError && !hasVisibleFieldErrors && (
            <ErrorAlert error={createSetup.error} hint={tokenHint} />
          )}
          <Button type="submit" disabled={createSetup.isPending}>
            {createSetup.isPending ? t("setup.submitting") : t("setup.submit")}
          </Button>
        </FieldGroup>
      </form>
    </AuthCard>
  )
}
