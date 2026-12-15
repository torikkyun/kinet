import { useEffect, useRef, useState, type FormEvent } from "react"
import { useNavigate } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
import { Button } from "@/components/ui/button"
import { PasswordInput } from "@/components/password-input"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH } from "@/lib/password"
import { AuthCard } from "@/features/auth/components/auth-card"
import { ErrorAlert } from "@/components/error-alert"
import { useResetPassword } from "@/features/auth/hooks/use-auth-actions"
import { useHashToken } from "@/features/auth/token"

export function ResetPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { token } = useHashToken()
  const resetPassword = useResetPassword()
  const [password, setPassword] = useState("")
  const [confirm, setConfirm] = useState("")
  const [formError, setFormError] = useState<string | null>(null)
  const confirmRef = useRef<HTMLInputElement>(null)

  // R5: link mới trong cùng tab phải bỏ lỗi/thành công của link cũ.
  useEffect(() => {
    resetPassword.reset()
  }, [token, resetPassword.reset])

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
      <AuthCard title={t("reset.successTitle")} description={t("reset.successDescription")}>
        <Button variant="outline" onClick={() => void navigate({ to: "/login" })}>
          {t("auth.backToLogin")}
        </Button>
      </AuthCard>
    )
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    resetPassword.reset()

    if (!token) return

    if (password !== confirm) {
      setFormError(t("auth.passwordMismatch"))
      confirmRef.current?.focus()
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
      <form onSubmit={handleSubmit}>
        <FieldGroup>
          <Field>
            <FieldLabel htmlFor="password">{t("reset.password")}</FieldLabel>
            <PasswordInput
              id="password"
              autoComplete="new-password"
              minLength={PASSWORD_MIN_LENGTH}
              maxLength={PASSWORD_MAX_LENGTH}
              value={password}
              onValueChange={(value) => {
                setPassword(value)
                setFormError(null)
                resetPassword.reset()
              }}
              required
            />
            <FieldDescription>{t("auth.passwordHint")}</FieldDescription>
          </Field>
          <Field data-invalid={formError ? true : undefined}>
            <FieldLabel htmlFor="confirm">{t("reset.confirm")}</FieldLabel>
            <PasswordInput
              id="confirm"
              ref={confirmRef}
              autoComplete="new-password"
              minLength={PASSWORD_MIN_LENGTH}
              maxLength={PASSWORD_MAX_LENGTH}
              value={confirm}
              onValueChange={(value) => {
                setConfirm(value)
                setFormError(null)
                resetPassword.reset()
              }}
              aria-invalid={formError ? true : undefined}
              aria-describedby={formError ? "reset-confirm-error" : undefined}
              required
            />
            {formError && <FieldError id="reset-confirm-error">{formError}</FieldError>}
          </Field>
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
