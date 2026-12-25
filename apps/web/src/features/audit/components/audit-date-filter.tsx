import { ChevronDownIcon } from "lucide-react"
import { enUS, vi } from "react-day-picker/locale"
import { useTranslation } from "react-i18next"

import { Button } from "@/components/ui/button"
import { Calendar } from "@/components/ui/calendar"
import { Field, FieldLabel } from "@/components/ui/field"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"

import { auditDatePresetRange, formatAuditDate, localDateValue, type AuditSearch } from "../audit-utils"

function localDate(value?: string): Date | undefined {
  if (!value) return undefined
  const [year, month, day] = value.split("-").map(Number)
  return new Date(year, month - 1, day)
}

export function AuditDateFilter({
  search,
  updateSearch,
  t,
  language,
}: {
  search: AuditSearch
  updateSearch: (patch: Partial<AuditSearch>) => void
  t: ReturnType<typeof useTranslation>["t"]
  language: string
}) {
  const from = localDate(search.from)
  const to = localDate(search.to)
  const locale = language.startsWith("vi") ? vi : enUS
  const rangeDates = [search.from, search.to].filter((value): value is string => Boolean(value))
  const dateLabel = rangeDates.length
    ? rangeDates.map((value) => formatAuditDate(value, language)).join(" – ")
    : t("audit.allDates")
  const presets = (["today", "last7Days", "last30Days"] as const).map((preset) => ({
    preset,
    range: auditDatePresetRange(preset),
  }))

  return (
    <Field>
      <FieldLabel htmlFor="audit-date">{t("audit.dateRange")}</FieldLabel>
      <Popover>
        <PopoverTrigger render={<Button id="audit-date" variant="outline" className="justify-between border-input font-normal" />}>
          <span className="truncate">{dateLabel}</span>
          <ChevronDownIcon data-icon="inline-end" />
        </PopoverTrigger>
        <PopoverContent align="start" className="w-auto p-0" aria-label={t("audit.dateRange")}>
          <div className="flex flex-wrap gap-2 p-2 pb-0">
            {presets.map(({ preset, range }) => (
              <Button
                key={preset}
                variant={search.from === range.from && search.to === range.to ? "secondary" : "outline"}
                size="sm"
                onClick={() => updateSearch(range)}
              >
                {t(`audit.${preset}`)}
              </Button>
            ))}
          </div>
          <Calendar
            mode="range"
            locale={locale}
            selected={from ? { from, to } : undefined}
            defaultMonth={from ?? new Date()}
            disabled={{ after: new Date() }}
            onSelect={(range) => updateSearch({
              from: range?.from ? localDateValue(range.from) : undefined,
              to: range?.to ? localDateValue(range.to) : undefined,
            })}
          />
          <div className="flex justify-end p-2 pt-0">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => updateSearch({ from: undefined, to: undefined })}
            >
              {t("audit.clearDate")}
            </Button>
          </div>
        </PopoverContent>
      </Popover>
    </Field>
  )
}
