import { useEffect, useMemo, useRef, useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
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

export function GodSettingsPage() {
  const { t } = useTranslation()
  const settings = useInstanceSettings()
  const updateSettings = useUpdateInstanceSettings()
  const [timezone, setTimezone] = useState("")
  const [knownTimezones, setKnownTimezones] = useState<string[]>([])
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

  useEffect(() => {
    if (savedTimezone === undefined) return
    setKnownTimezones((current) =>
      current.includes(savedTimezone) ? current : [...current, savedTimezone],
    )
  }, [savedTimezone])

  // The API validates with zoneinfo, whose list can differ from the browser's.
  const timezoneOptions = useMemo(() => {
    const zones = Intl.supportedValuesOf("timeZone")
    const missing = knownTimezones.filter((zone) => !zones.includes(zone))
    if (missing.length > 0) {
      return [...missing, ...zones]
    }
    return zones
  }, [knownTimezones])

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
  const fieldInvalid =
    updateSettings.error instanceof ApiError &&
    updateSettings.error.code === "VALIDATION_FAILED"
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
                  <FieldError>{t("errors.VALIDATION_FAILED")}</FieldError>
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
