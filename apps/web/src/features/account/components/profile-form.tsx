import { useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { getApiFieldErrors } from "@/api/field-errors"
import type { Me } from "@/api/endpoints/auth"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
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
  const hasVisibleFieldErrors = fieldErrors.has("name") || fieldErrors.has("locale")
  const dirty = name.trim() !== me.name || (locale !== null && locale !== me.locale)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    updateProfile.reset()
    try {
      await updateProfile.mutateAsync({ name, locale: locale ?? me.locale })
      setLocale(null)
      toast.success(t("account.saved"))
    } catch {
      // Lỗi hiển thị qua updateProfile.error.
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("account.profileTitle")}</CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit}>
          <FieldGroup>
            <Field data-invalid={fieldErrors.has("name") || undefined}>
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
                aria-invalid={fieldErrors.has("name") || undefined}
                aria-describedby={fieldErrors.has("name") ? "account-name-error" : undefined}
                required
              />
              {fieldErrors.has("name") && (
                <FieldError id="account-name-error">{t("errors.VALIDATION_FAILED")}</FieldError>
              )}
            </Field>
            <Field>
              <FieldLabel htmlFor="account-email">{t("account.email")}</FieldLabel>
              <Input id="account-email" type="email" value={me.email} disabled readOnly />
            </Field>
            <Field data-invalid={fieldErrors.has("locale") || undefined}>
              <FieldLabel htmlFor="account-locale">{t("account.locale")}</FieldLabel>
              <LocaleSelect
                id="account-locale"
                value={locale ?? me.locale}
                onValueChange={(next) => {
                  setLocale(next)
                  updateProfile.reset()
                }}
                ariaInvalid={fieldErrors.has("locale")}
                ariaDescribedBy={fieldErrors.has("locale") ? "account-locale-error" : undefined}
              />
              {fieldErrors.has("locale") && (
                <FieldError id="account-locale-error">{t("errors.VALIDATION_FAILED")}</FieldError>
              )}
            </Field>
            {updateProfile.isError && !hasVisibleFieldErrors && (
              <ErrorAlert error={updateProfile.error} />
            )}
            <Button type="submit" disabled={!dirty || updateProfile.isPending}>
              {updateProfile.isPending ? t("account.saving") : t("account.save")}
            </Button>
          </FieldGroup>
        </form>
      </CardContent>
    </Card>
  )
}
