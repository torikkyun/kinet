import { useState, type FormEvent } from "react"
import { Link, useNavigate } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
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
import { useActivate } from "@/features/auth/hooks/use-auth-actions"
import { useHashToken } from "@/features/auth/token"

const INVALID_TOKEN = new ApiError(400, "TOKEN_INVALID")

export function ActivatePage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { ready, token } = useHashToken()
  const activate = useActivate()
  const [name, setName] = useState("")
  const [password, setPassword] = useState("")
  const [confirm, setConfirm] = useState("")
  const [formError, setFormError] = useState<string | null>(null)

  if (!ready) return <AuthLoading />

  if (!token) {
    return (
      <AuthCard
        title={t("auth.invalidLinkTitle")}
        description={t("auth.invalidLinkDescription")}
        footer={<Link to="/login">{t("auth.backToLogin")}</Link>}
      >
        <ErrorAlert error={INVALID_TOKEN} hint={t("activate.invalidHint")} />
      </AuthCard>
    )
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)

    if (!token) return

    if (!name.trim()) {
      setFormError(t("auth.nameRequired"))
      return
    }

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
      await activate.mutateAsync({ token, name, password })
      await navigate({ to: "/" })
    } catch {
      // Lỗi hiển thị qua activate.error.
    }
  }

  return (
    <AuthCard title={t("activate.title")} description={t("activate.description")}>
      <form onSubmit={handleSubmit} noValidate>
        <FieldGroup>
          <Field>
            <FieldLabel htmlFor="name">{t("activate.name")}</FieldLabel>
            <Input
              id="name"
              autoComplete="name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              required
            />
          </Field>
          <Field data-invalid={formError ? true : undefined}>
            <FieldLabel htmlFor="password">{t("activate.password")}</FieldLabel>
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
            <FieldLabel htmlFor="confirm">{t("activate.confirm")}</FieldLabel>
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
          {activate.isError && (
            <ErrorAlert
              error={activate.error}
              hint={
                activate.error instanceof ApiError && activate.error.code === "TOKEN_INVALID"
                  ? t("activate.invalidHint")
                  : undefined
              }
            />
          )}
          <Button type="submit" disabled={activate.isPending}>
            {activate.isPending ? t("activate.submitting") : t("activate.submit")}
          </Button>
        </FieldGroup>
      </form>
    </AuthCard>
  )
}
