import { useState, type FormEvent } from "react"
import { CircleCheckIcon } from "lucide-react"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH, passwordProblem } from "@/lib/password"
import { ErrorAlert } from "@/components/error-alert"
import { useChangePassword } from "@/features/account/hooks/use-change-password"

export function PasswordForm() {
  const { t } = useTranslation()
  const changePassword = useChangePassword()
  const [currentPassword, setCurrentPassword] = useState("")
  const [newPassword, setNewPassword] = useState("")
  const [confirmPassword, setConfirmPassword] = useState("")
  const [formError, setFormError] = useState<string | null>(null)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)

    if (!currentPassword) {
      setFormError(t("auth.currentPasswordRequired"))
      return
    }

    const problem = passwordProblem(newPassword)
    if (problem) {
      setFormError(t(problem === "too_short" ? "auth.passwordTooShort" : "auth.passwordTooLong"))
      return
    }
    if (newPassword !== confirmPassword) {
      setFormError(t("auth.passwordMismatch"))
      return
    }

    try {
      await changePassword.mutateAsync({ current_password: currentPassword, new_password: newPassword })
      setCurrentPassword("")
      setNewPassword("")
      setConfirmPassword("")
    } catch {
      // Lỗi hiển thị qua changePassword.error.
    }
  }

  const invalidCurrentPassword =
    changePassword.error instanceof ApiError &&
    changePassword.error.code === "INVALID_CREDENTIALS"

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("account.passwordTitle")}</CardTitle>
        <CardDescription>{t("account.passwordDescription")}</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit} noValidate>
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="current-password">{t("account.currentPassword")}</FieldLabel>
              <Input
                id="current-password"
                type="password"
                autoComplete="current-password"
                value={currentPassword}
                onChange={(event) => setCurrentPassword(event.target.value)}
                required
              />
            </Field>
            <Field data-invalid={formError ? true : undefined}>
              <FieldLabel htmlFor="new-password">{t("account.newPassword")}</FieldLabel>
              <Input
                id="new-password"
                type="password"
                autoComplete="new-password"
                minLength={PASSWORD_MIN_LENGTH}
                maxLength={PASSWORD_MAX_LENGTH}
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
                aria-invalid={formError ? true : undefined}
                required
              />
              <FieldDescription>{t("auth.passwordHint")}</FieldDescription>
            </Field>
            <Field data-invalid={formError ? true : undefined}>
              <FieldLabel htmlFor="confirm-password">{t("account.confirmPassword")}</FieldLabel>
              <Input
                id="confirm-password"
                type="password"
                autoComplete="new-password"
                minLength={PASSWORD_MIN_LENGTH}
                maxLength={PASSWORD_MAX_LENGTH}
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
                aria-invalid={formError ? true : undefined}
                required
              />
            </Field>
            {formError && <FieldError>{formError}</FieldError>}
            {changePassword.isSuccess && (
              <Alert>
                <CircleCheckIcon />
                <AlertTitle>{t("account.passwordChanged")}</AlertTitle>
                <AlertDescription>{t("account.passwordChangedDescription")}</AlertDescription>
              </Alert>
            )}
            {changePassword.isError && (
              <ErrorAlert
                error={changePassword.error}
                hint={invalidCurrentPassword ? t("account.currentPasswordInvalid") : undefined}
              />
            )}
            <Button type="submit" disabled={changePassword.isPending}>
              {changePassword.isPending ? t("account.changingPassword") : t("account.changePassword")}
            </Button>
          </FieldGroup>
        </form>
      </CardContent>
    </Card>
  )
}
