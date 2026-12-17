import { useEffect, useRef, useState, type FormEvent } from "react"
import { Link, useNavigate } from "@tanstack/react-router"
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
import { Input } from "@/components/ui/input"
import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH } from "@/lib/password"
import { AuthCard } from "@/features/auth/components/auth-card"
import { ErrorAlert } from "@/components/error-alert"
import { useActivate } from "@/features/auth/hooks/use-auth-actions"
import { useHashToken } from "@/features/auth/token"

export function ActivatePage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { token } = useHashToken()
  const activate = useActivate()
  const [name, setName] = useState("")
  const [password, setPassword] = useState("")
  const [confirm, setConfirm] = useState("")
  const [formError, setFormError] = useState<string | null>(null)
  const confirmRef = useRef<HTMLInputElement>(null)

  // R5: link mới trong cùng tab phải bỏ lỗi/thành công của link cũ.
  useEffect(() => {
    activate.reset()
  }, [token, activate.reset])

  if (!token) {
    return (
      <AuthCard
        title={t("auth.invalidLinkTitle")}
        description={t("activate.invalidHint")}
        footer={
          <Button variant="link" size="sm" nativeButton={false} render={<Link to="/login" />}>
            {t("auth.backToLogin")}
          </Button>
        }
      />
    )
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    activate.reset()

    if (!token) return

    if (password !== confirm) {
      setFormError(t("auth.passwordMismatch"))
      confirmRef.current?.focus()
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
      <form onSubmit={handleSubmit}>
        <FieldGroup>
          <Field>
            <FieldLabel htmlFor="name">{t("activate.name")}</FieldLabel>
            <Input
              id="name"
              autoComplete="name"
              pattern=".*\S.*"
              value={name}
              onChange={(event) => {
                setName(event.target.value)
                activate.reset()
              }}
              required
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="password">{t("activate.password")}</FieldLabel>
            <PasswordInput
              id="password"
              autoComplete="new-password"
              minLength={PASSWORD_MIN_LENGTH}
              maxLength={PASSWORD_MAX_LENGTH}
              value={password}
              onValueChange={(value) => {
                setPassword(value)
                setFormError(null)
                activate.reset()
              }}
              required
            />
            <FieldDescription>{t("auth.passwordHint")}</FieldDescription>
          </Field>
          <Field data-invalid={formError ? true : undefined}>
            <FieldLabel htmlFor="confirm">{t("activate.confirm")}</FieldLabel>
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
                activate.reset()
              }}
              aria-invalid={formError ? true : undefined}
              aria-describedby={formError ? "activate-confirm-error" : undefined}
              required
            />
            {formError && <FieldError id="activate-confirm-error">{formError}</FieldError>}
          </Field>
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
