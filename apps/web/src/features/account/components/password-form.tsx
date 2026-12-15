import { useRef, useState, type FormEvent } from "react"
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
import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH } from "@/lib/password"
import { ErrorAlert } from "@/components/error-alert"
import { useChangePassword } from "@/features/account/hooks/use-change-password"

export function PasswordForm({ email }: { email: string }) {
  const { t } = useTranslation()
  const changePassword = useChangePassword()
  const [currentPassword, setCurrentPassword] = useState("")
  const [newPassword, setNewPassword] = useState("")
  const [confirmPassword, setConfirmPassword] = useState("")
  const [formError, setFormError] = useState<string | null>(null)
  const currentRef = useRef<HTMLInputElement>(null)
  const confirmRef = useRef<HTMLInputElement>(null)

  const invalidCurrentPassword =
    changePassword.error instanceof ApiError &&
    changePassword.error.code === "INVALID_CREDENTIALS"

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    setFormError(null)
    changePassword.reset()

    if (newPassword !== confirmPassword) {
      setFormError(t("auth.passwordMismatch"))
      confirmRef.current?.focus()
      return
    }

    try {
      await changePassword.mutateAsync({
        current_password: currentPassword,
        new_password: newPassword,
      })
      setCurrentPassword("")
      setNewPassword("")
      setConfirmPassword("")
    } catch (error) {
      // R9: sai mật khẩu hiện tại thì focus ô đó, lỗi khác đưa focus về nút gửi.
      if (error instanceof ApiError && error.code === "INVALID_CREDENTIALS") {
        currentRef.current?.focus()
      } else {
        // Nút còn disabled tới lần render kế tiếp nên chờ một frame mới focus được.
        requestAnimationFrame(() =>
          form.querySelector<HTMLButtonElement>('button[type="submit"]')?.focus()
        )
      }
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("account.passwordTitle")}</CardTitle>
        <CardDescription>{t("account.passwordDescription")}</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit}>
          <input
            type="text"
            name="username"
            autoComplete="username"
            value={email}
            className="sr-only"
            tabIndex={-1}
            readOnly
            aria-hidden="true"
          />
          <FieldGroup>
            <Field data-invalid={invalidCurrentPassword || undefined}>
              <FieldLabel htmlFor="current-password">{t("account.currentPassword")}</FieldLabel>
              <Input
                id="current-password"
                ref={currentRef}
                type="password"
                autoComplete="current-password"
                value={currentPassword}
                onChange={(event) => {
                  setCurrentPassword(event.target.value)
                  changePassword.reset()
                }}
                aria-invalid={invalidCurrentPassword || undefined}
                aria-describedby={
                  invalidCurrentPassword ? "current-password-error" : undefined
                }
                required
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="new-password">{t("account.newPassword")}</FieldLabel>
              <Input
                id="new-password"
                type="password"
                autoComplete="new-password"
                minLength={PASSWORD_MIN_LENGTH}
                maxLength={PASSWORD_MAX_LENGTH}
                value={newPassword}
                onChange={(event) => {
                  setNewPassword(event.target.value)
                  setFormError(null)
                  changePassword.reset()
                }}
                required
              />
              <FieldDescription>{t("auth.passwordHint")}</FieldDescription>
            </Field>
            <Field data-invalid={formError ? true : undefined}>
              <FieldLabel htmlFor="confirm-password">{t("account.confirmPassword")}</FieldLabel>
              <Input
                id="confirm-password"
                ref={confirmRef}
                type="password"
                autoComplete="new-password"
                minLength={PASSWORD_MIN_LENGTH}
                maxLength={PASSWORD_MAX_LENGTH}
                value={confirmPassword}
                onChange={(event) => {
                  setConfirmPassword(event.target.value)
                  setFormError(null)
                  changePassword.reset()
                }}
                aria-invalid={formError ? true : undefined}
                aria-describedby={formError ? "confirm-password-error" : undefined}
                required
              />
              {formError && <FieldError id="confirm-password-error">{formError}</FieldError>}
            </Field>
            {changePassword.isSuccess && (
              <Alert>
                <CircleCheckIcon />
                <AlertTitle>{t("account.passwordChanged")}</AlertTitle>
                <AlertDescription>{t("account.passwordChangedDescription")}</AlertDescription>
              </Alert>
            )}
            {changePassword.isError && (
              <div id={invalidCurrentPassword ? "current-password-error" : undefined}>
                <ErrorAlert
                  error={changePassword.error}
                  hint={invalidCurrentPassword ? t("account.currentPasswordInvalid") : undefined}
                />
              </div>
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
