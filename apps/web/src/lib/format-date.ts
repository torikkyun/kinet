const CALENDAR_DATE = /^(\d{4})-(\d{2})-(\d{2})$/

// A bare YYYY-MM-DD is a calendar date: build it locally so the time zone cannot shift the day.
function parseDate(value: string): Date {
  const match = CALENDAR_DATE.exec(value)
  return match
    ? new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
    : new Date(value)
}

export function formatDate(value: string | null | undefined, language: string): string | null {
  if (!value) return null
  const date = parseDate(value)
  if (Number.isNaN(date.getTime())) return null
  return new Intl.DateTimeFormat(language, { day: "2-digit", month: "2-digit", year: "numeric" }).format(date)
}

export function formatDateTime(
  value: string | null | undefined,
  language: string,
  { seconds = false }: { seconds?: boolean } = {},
): string | null {
  const day = formatDate(value, language)
  if (!value || !day) return null
  const time = new Intl.DateTimeFormat(language, {
    hour: "2-digit",
    minute: "2-digit",
    second: seconds ? "2-digit" : undefined,
  }).format(new Date(value))
  return `${day} ${time}`
}
