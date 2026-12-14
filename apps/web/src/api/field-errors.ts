import { ApiError } from "@/api/client"

export function getApiFieldErrors(error: unknown): Set<string> {
  if (!(error instanceof ApiError) || error.code !== "VALIDATION_FAILED") return new Set()
  const errors = error.params?.errors
  if (!Array.isArray(errors)) return new Set()

  return new Set(
    errors.flatMap((entry) => {
      if (!entry || typeof entry !== "object" || !("loc" in entry) || !Array.isArray(entry.loc)) {
        return []
      }

      const location = entry.loc.filter(
        (part: unknown): part is string | number =>
          typeof part === "string" || typeof part === "number"
      )
      if (location.length !== entry.loc.length) return []
      const fieldPath = location[0] === "body" ? location.slice(1) : location
      return fieldPath.length ? [fieldPath.join(".")] : []
    })
  )
}
