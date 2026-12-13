const AUTH_PATHS = ["/login", "/setup", "/forgot", "/reset", "/activate"]

// Chỉ nhận đường dẫn nội bộ: chặn URL tuyệt đối và dạng //host (kể cả //\host).
export function internalPath(value: unknown): string | null {
  if (typeof value !== "string" || !value.startsWith("/")) return null
  if (value.startsWith("//") || value.includes("\\")) return null
  return value
}

export function isAuthPath(pathname: string): boolean {
  return AUTH_PATHS.some((path) => pathname === path || pathname.startsWith(`${path}/`))
}
