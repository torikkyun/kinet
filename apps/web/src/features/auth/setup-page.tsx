import { useEffect, useState, type FormEvent } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
import { queryKeys } from "@/api/query-keys"
import { Button } from "@/components/ui/button"
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { LocaleSelect } from "@/components/locale-select"
import { useSetupStatus } from "@/hooks/use-setup-status"
import { getStoredLanguage, setLanguage, type Language } from "@/lib/i18n"
import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH, passwordProblem } from "@/lib/password"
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
  const [formError, setFormError] = useState<string | null>(null)

  useEffect(() => {
    if (setupStatus.data?.closed) void navigate({ to: "/login", replace: true })
  }, [setupStatus.data?.closed, navigate])

  useEffect(() => {
    if (createSetup.error instanceof ApiError && createSetup.error.code === "SETUP_CLOSED") {
      // S9: cache cũ nói instance còn mở sẽ đẩy ngược về /setup; đánh dấu đã đóng
      // để effect phía trên chuyển sang /login.
      queryClient.setQueryData(queryKeys.setup, { closed: true, requires_token: false })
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

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)

    const problem = passwordProblem(password)
    if (problem) {
      setFormError(t(problem === "too_short" ? "auth.passwordTooShort" : "auth.passwordTooLong"))
      return
    }
    if (requiresToken && !token.trim()) {
      setFormError(t("setup.tokenRequired"))
      return
    }

    try {
      await createSetup.mutateAsync({
        name,
        email,
        password,
        locale,
        token: token.trim() || null,
      })
      await navigate({ to: "/" })
    } catch {
      // Lỗi hiển thị qua createSetup.error.
    }
  }

  const tokenHint =
    createSetup.error instanceof ApiError && createSetup.error.code === "SETUP_TOKEN_INVALID"
      ? t("setup.tokenInvalidHint")
      : undefined

  return (
    <AuthCard title={t("setup.title")} description={t("setup.description")}>
      <form onSubmit={handleSubmit} noValidate>
        <FieldGroup>
          <Field>
            <FieldLabel htmlFor="name">{t("setup.name")}</FieldLabel>
            <Input
              id="name"
              autoComplete="name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              required
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="email">{t("setup.email")}</FieldLabel>
            <Input
              id="email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              required
            />
          </Field>
          <Field data-invalid={formError ? true : undefined}>
            <FieldLabel htmlFor="password">{t("setup.password")}</FieldLabel>
            <Input
              id="password"
              type="password"
              autoComplete="new-password"
              minLength={PASSWORD_MIN_LENGTH}
              maxLength={PASSWORD_MAX_LENGTH}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              aria-invalid={formError ? true : undefined}
              required
            />
            <FieldDescription>{t("auth.passwordHint")}</FieldDescription>
          </Field>
          <Field>
            <FieldLabel htmlFor="locale">{t("setup.locale")}</FieldLabel>
            <LocaleSelect
              id="locale"
              value={locale}
              onValueChange={(next) => {
                setLocale(next)
                setLanguage(next)
              }}
            />
          </Field>
          {requiresToken && (
            <Field>
              <FieldLabel htmlFor="token">{t("setup.token")}</FieldLabel>
              <Input
                id="token"
                autoComplete="off"
                value={token}
                onChange={(event) => setToken(event.target.value)}
                required
              />
              <FieldDescription>{t("setup.tokenHint")}</FieldDescription>
            </Field>
          )}
          {formError && <FieldError>{formError}</FieldError>}
          {createSetup.isError && <ErrorAlert error={createSetup.error} hint={tokenHint} />}
          <Button type="submit" disabled={createSetup.isPending}>
            {createSetup.isPending ? t("setup.submitting") : t("setup.submit")}
          </Button>
        </FieldGroup>
      </form>
    </AuthCard>
  )
}
