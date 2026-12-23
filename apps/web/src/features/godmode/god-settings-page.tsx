import { useEffect, useMemo, useRef, useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
import { getApiFieldErrors } from "@/api/field-errors"
import { ErrorAlert } from "@/components/error-alert"
import { NotFound } from "@/components/not-found"
import { PageHeader } from "@/components/page-header"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Combobox,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxInput,
  ComboboxItem,
  ComboboxList,
} from "@/components/ui/combobox"
import {
  Field,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Skeleton } from "@/components/ui/skeleton"

import {
  useInstanceSettings,
  useUpdateInstanceSettings,
} from "./hooks/use-instance-settings"

// Chromium lists legacy IANA names that the API's zoneinfo rejects; map them to current names.
const LEGACY_TIMEZONE_NAMES: Record<string, string> = {
  "Africa/Asmera": "Africa/Asmara",
  "America/Buenos_Aires": "America/Argentina/Buenos_Aires",
  "America/Catamarca": "America/Argentina/Catamarca",
  "America/Cordoba": "America/Argentina/Cordoba",
  "America/Godthab": "America/Nuuk",
  "America/Indianapolis": "America/Indiana/Indianapolis",
  "America/Jujuy": "America/Argentina/Jujuy",
  "America/Louisville": "America/Kentucky/Louisville",
  "America/Mendoza": "America/Argentina/Mendoza",
  "Asia/Calcutta": "Asia/Kolkata",
  "Asia/Katmandu": "Asia/Kathmandu",
  "Asia/Rangoon": "Asia/Yangon",
  "Asia/Saigon": "Asia/Ho_Chi_Minh",
  "Atlantic/Faeroe": "Atlantic/Faroe",
  "Europe/Kiev": "Europe/Kyiv",
  "Pacific/Enderbury": "Pacific/Kanton",
  "Pacific/Ponape": "Pacific/Pohnpei",
  "Pacific/Truk": "Pacific/Chuuk",
}

export function GodSettingsPage() {
  const { t } = useTranslation()
  const settings = useInstanceSettings()
  const updateSettings = useUpdateInstanceSettings()
  const [timezone, setTimezone] = useState("")
  const baseline = useRef<string | undefined>(undefined)
  const inFlight = useRef(false)
  const savedTimezone = settings.data?.timezone

  useEffect(() => {
    if (savedTimezone === undefined) return
    if (baseline.current === undefined || timezone === baseline.current) {
      setTimezone(savedTimezone)
    }
    baseline.current = savedTimezone
  }, [savedTimezone, timezone])

  // The API validates with zoneinfo, whose list can differ from the browser's.
  const timezoneOptions = useMemo(() => {
    const zones = Array.from(
      new Set(
        Intl.supportedValuesOf("timeZone").map(
          (zone) => LEGACY_TIMEZONE_NAMES[zone] ?? zone,
        ),
      ),
    ).sort()
    if (savedTimezone && !zones.includes(savedTimezone)) {
      return [savedTimezone, ...zones]
    }
    return zones
  }, [savedTimezone])

  if (!settings.data) {
    if (settings.isError) {
      if (settings.error instanceof ApiError && settings.error.status === 404) {
        return <NotFound />
      }
      return (
        <div className="flex flex-col items-start gap-3">
          <ErrorAlert error={settings.error} />
          <Button variant="outline" onClick={() => void settings.refetch()}>
            {t("common.retry")}
          </Button>
        </div>
      )
    }
    return <Skeleton className="h-64 w-full" />
  }

  const saved = settings.data.timezone
  const hasChanges = timezone.trim().length > 0 && timezone !== saved
  const fieldInvalid = getApiFieldErrors(updateSettings.error).has("timezone")
  const showGeneralError = updateSettings.isError && !fieldInvalid

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!hasChanges || inFlight.current) return

    inFlight.current = true
    updateSettings.reset()
    try {
      const updated = await updateSettings.mutateAsync({ timezone })
      baseline.current = updated.timezone
      setTimezone(updated.timezone)
      toast.success(t("instanceSettings.saved"))
    } catch {
      // The mutation error stays beside the field or in the form.
    } finally {
      inFlight.current = false
    }
  }

  return (
    <div className="flex min-w-0 flex-col gap-6">
      <PageHeader
        title={t("godNav.settings")}
        description={t("instanceSettings.description")}
      />
      <Card>
        <CardHeader>
          <CardTitle>{t("instanceSettings.title")}</CardTitle>
          <CardDescription>{t("instanceSettings.cardDescription")}</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={submit}>
            <FieldGroup>
              <Field data-invalid={fieldInvalid || undefined}>
                <FieldLabel htmlFor="instance-timezone">
                  {t("instanceSettings.timezone")}
                </FieldLabel>
                <Combobox
                  items={timezoneOptions}
                  value={timezone || null}
                  onValueChange={(value) => {
                    setTimezone(value ?? "")
                    updateSettings.reset()
                  }}
                >
                  <ComboboxInput
                    id="instance-timezone"
                    placeholder={t("instanceSettings.placeholder")}
                    aria-invalid={fieldInvalid || undefined}
                    aria-describedby={fieldInvalid ? "instance-timezone-error" : undefined}
                    autoComplete="off"
                  />
                  <ComboboxContent>
                    <ComboboxEmpty>{t("instanceSettings.empty")}</ComboboxEmpty>
                    <ComboboxList>
                      {(item) => (
                        <ComboboxItem key={item} value={item}>
                          {item}
                        </ComboboxItem>
                      )}
                    </ComboboxList>
                  </ComboboxContent>
                </Combobox>
                {fieldInvalid && (
                  <FieldError id="instance-timezone-error">
                    {t("instanceSettings.timezoneInvalid")}
                  </FieldError>
                )}
              </Field>
              {showGeneralError && <ErrorAlert error={updateSettings.error} />}
              <div className="flex flex-wrap gap-2">
                <Button
                  type="submit"
                  disabled={!hasChanges || updateSettings.isPending}
                >
                  {updateSettings.isPending
                    ? t("instanceSettings.saving")
                    : t("instanceSettings.save")}
                </Button>
              </div>
            </FieldGroup>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}
