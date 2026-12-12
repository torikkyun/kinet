import { useState, type FormEvent } from "react"
import { Link, useNavigate } from "@tanstack/react-router"
import { CircleCheckIcon } from "lucide-react"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH, passwordProblem } from "@/lib/password"
import { AuthCard } from "@/features/auth/components/auth-card"
import { AuthLoading } from "@/features/auth/components/auth-loading"
import { ErrorAlert } from "@/components/error-alert"
import { useResetPassword } from "@/features/auth/hooks/use-auth-actions"
import { useHashToken } from "@/features/auth/token"

export function ResetPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { ready, token } = useHashToken()
  const resetPassword = useResetPassword()
  const [password, setPassword] = useState("")
  const [confirm, setConfirm] = useState("")
  const [formError, setFormError] = useState<string | null>(null)

  if (!ready) return <AuthLoading />

  if (!token) {
    return (
      <AuthCard title={t("auth.invalidLinkTitle")} description={t("auth.invalidLinkDescription")}>
        <Button variant="outline" onClick={() => void navigate({ to: "/forgot" })}>
          {t("reset.requestNew")}
        </Button>
      </AuthCard>
    )
  }

  if (resetPassword.isSuccess) {
    return (
      <AuthCard
        title={t("reset.successTitle")}
        description={t("reset.successDescription")}
        footer={<Link to="/login">{t("auth.backToLogin")}</Link>}
      >
        <Alert>
          <CircleCheckIcon />
          <AlertTitle>{t("reset.successTitle")}</AlertTitle>
          <AlertDescription>{t("reset.successDescription")}</AlertDescription>
        </Alert>
      </AuthCard>
    )
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)

    if (!token) return

    const problem = passwordProblem(password)
    if (problem) {
      setFormError(t(problem === "too_short" ? "auth.passwordTooShort" : "auth.passwordTooLong"))
      return
    }
    if (password !== confirm) {
      setFormError(t("auth.passwordMismatch"))
      return
    }

    try {
      await resetPassword.mutateAsync({ token, password })
    } catch {
      // Lỗi hiển thị qua resetPassword.error.
    }
  }

  return (
    <AuthCard title={t("reset.title")} description={t("reset.description")}>
      <form onSubmit={handleSubmit} noValidate>
        <FieldGroup>
          <Field data-invalid={formError ? true : undefined}>
            <FieldLabel htmlFor="password">{t("reset.password")}</FieldLabel>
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
          <Field data-invalid={formError ? true : undefined}>
            <FieldLabel htmlFor="confirm">{t("reset.confirm")}</FieldLabel>
            <Input
              id="confirm"
              type="password"
              autoComplete="new-password"
              minLength={PASSWORD_MIN_LENGTH}
              maxLength={PASSWORD_MAX_LENGTH}
              value={confirm}
              onChange={(event) => setConfirm(event.target.value)}
              aria-invalid={formError ? true : undefined}
              required
            />
          </Field>
          {formError && <FieldError>{formError}</FieldError>}
          {resetPassword.isError && (
            <ErrorAlert
              error={resetPassword.error}
              hint={
                resetPassword.error instanceof ApiError &&
                resetPassword.error.code === "TOKEN_INVALID"
                  ? t("reset.invalidHint")
                  : undefined
              }
            />
          )}
          <Button type="submit" disabled={resetPassword.isPending}>
            {resetPassword.isPending ? t("reset.submitting") : t("reset.submit")}
          </Button>
        </FieldGroup>
      </form>
    </AuthCard>
  )
}
