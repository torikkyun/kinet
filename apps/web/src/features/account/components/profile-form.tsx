import { useState, type FormEvent } from "react"
import { CircleCheckIcon } from "lucide-react"
import { useTranslation } from "react-i18next"

import { getApiFieldErrors } from "@/api/field-errors"
import type { Me } from "@/api/endpoints/auth"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Field, FieldGroup, FieldLabel, FieldError } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { LocaleSelect } from "@/components/locale-select"
import { useUpdateProfile } from "@/hooks/use-update-profile"
import type { Language } from "@/lib/i18n"
import { ErrorAlert } from "@/components/error-alert"

export function ProfileForm({ me }: { me: Me }) {
  const { t } = useTranslation()
  const updateProfile = useUpdateProfile()
  const [name, setName] = useState(me.name)
  const [locale, setLocale] = useState<Language | null>(null)
  const fieldErrors = getApiFieldErrors(updateProfile.error)
  const hasFieldError = (field: string) => fieldErrors.has(field)
  const hasVisibleFieldErrors = hasFieldError("name") || hasFieldError("locale")

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    updateProfile.reset()
    try {
      await updateProfile.mutateAsync({ name, locale: locale ?? me.locale })
      setLocale(null)
    } catch {
      // Lỗi hiển thị qua updateProfile.error.
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("account.profileTitle")}</CardTitle>
        <CardDescription>{t("account.profileDescription")}</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit}>
          <FieldGroup>
            <Field data-invalid={hasFieldError("name") || undefined}>
              <FieldLabel htmlFor="account-name">{t("account.name")}</FieldLabel>
              <Input
                id="account-name"
                name="name"
                autoComplete="name"
                pattern=".*\S.*"
                value={name}
                onChange={(event) => {
                  setName(event.target.value)
                  updateProfile.reset()
                }}
                aria-invalid={hasFieldError("name") || undefined}
                aria-describedby={hasFieldError("name") ? "account-name-error" : undefined}
                required
              />
              {hasFieldError("name") && (
                <FieldError id="account-name-error">{t("errors.VALIDATION_FAILED")}</FieldError>
              )}
            </Field>
            <Field>
              <FieldLabel htmlFor="account-email">{t("account.email")}</FieldLabel>
              <Input id="account-email" type="email" value={me.email} disabled readOnly />
            </Field>
            <Field data-invalid={hasFieldError("locale") || undefined}>
              <FieldLabel htmlFor="account-locale">{t("account.locale")}</FieldLabel>
              <LocaleSelect
                id="account-locale"
                value={locale ?? me.locale}
                onValueChange={(next) => {
                  setLocale(next)
                  updateProfile.reset()
                }}
                ariaInvalid={hasFieldError("locale")}
                ariaDescribedBy={hasFieldError("locale") ? "account-locale-error" : undefined}
              />
              {hasFieldError("locale") && (
                <FieldError id="account-locale-error">{t("errors.VALIDATION_FAILED")}</FieldError>
              )}
            </Field>
            {updateProfile.isSuccess && (
              <Alert>
                <CircleCheckIcon />
                <AlertTitle>{t("account.saved")}</AlertTitle>
                <AlertDescription>{t("account.savedDescription")}</AlertDescription>
              </Alert>
            )}
            {updateProfile.isError && !hasVisibleFieldErrors && (
              <ErrorAlert error={updateProfile.error} />
            )}
            <Button type="submit" disabled={updateProfile.isPending}>
              {updateProfile.isPending ? t("account.saving") : t("account.save")}
            </Button>
          </FieldGroup>
        </form>
      </CardContent>
    </Card>
  )
}
