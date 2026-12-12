import { useState, type FormEvent } from "react"
import { Link } from "@tanstack/react-router"
import { MailCheckIcon } from "lucide-react"
import { useTranslation } from "react-i18next"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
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
        footer={<Link to="/login">{t("auth.backToLogin")}</Link>}
      >
        <Alert>
          <MailCheckIcon />
          <AlertTitle>{t("forgot.sentTitle")}</AlertTitle>
          <AlertDescription>{t("forgot.sentHint")}</AlertDescription>
        </Alert>
      </AuthCard>
    )
  }

  return (
    <AuthCard
      title={t("forgot.title")}
      description={t("forgot.description")}
      footer={<Link to="/login">{t("auth.backToLogin")}</Link>}
    >
      <form onSubmit={handleSubmit}>
        <FieldGroup>
          <Field data-invalid={forgotPassword.isError || undefined}>
            <FieldLabel htmlFor="email">{t("forgot.email")}</FieldLabel>
            <Input
              id="email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              aria-invalid={forgotPassword.isError || undefined}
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
