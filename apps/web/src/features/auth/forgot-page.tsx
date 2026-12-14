import { useState, type FormEvent } from "react"
import { Link } from "@tanstack/react-router"
import { MailCheckIcon } from "lucide-react"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { AuthCard } from "@/features/auth/components/auth-card"
import { ErrorAlert } from "@/components/error-alert"
import { useForgotPassword } from "@/features/auth/hooks/use-auth-actions"

export function ForgotPage() {
  const { t } = useTranslation()
  const forgotPassword = useForgotPassword()
  const [email, setEmail] = useState("")

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    try {
      await forgotPassword.mutateAsync(email)
    } catch {
      // Lỗi hiển thị qua forgotPassword.error.
    }
  }

  if (forgotPassword.isSuccess) {
    return (
      <AuthCard
        title={t("forgot.sentTitle")}
        description={t("forgot.sentDescription")}
        footer={
          <Button variant="link" size="sm" nativeButton={false} render={<Link to="/login" />}>
            {t("auth.backToLogin")}
          </Button>
        }
      >
        <Alert>
          <MailCheckIcon />
          <AlertDescription>{t("forgot.sentHint")}</AlertDescription>
        </Alert>
      </AuthCard>
    )
  }

  const fieldInvalid =
    forgotPassword.error instanceof ApiError && forgotPassword.error.code === "VALIDATION_FAILED"

  return (
    <AuthCard
      title={t("forgot.title")}
      description={t("forgot.description")}
      footer={
        <Button variant="link" size="sm" nativeButton={false} render={<Link to="/login" />}>
          {t("auth.backToLogin")}
        </Button>
      }
    >
      <form onSubmit={handleSubmit}>
        <FieldGroup>
          <Field data-invalid={fieldInvalid || undefined}>
            <FieldLabel htmlFor="email">{t("forgot.email")}</FieldLabel>
            <Input
              id="email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              aria-invalid={fieldInvalid || undefined}
              required
            />
            <FieldDescription>{t("forgot.privacy")}</FieldDescription>
          </Field>
          {forgotPassword.isError && <ErrorAlert error={forgotPassword.error} />}
          <Button type="submit" disabled={forgotPassword.isPending}>
            {forgotPassword.isPending ? t("forgot.submitting") : t("forgot.submit")}
          </Button>
        </FieldGroup>
      </form>
    </AuthCard>
  )
}
