const API_PATH = "/api/v1"

export const UNAUTHORIZED_EVENT = "kinet:unauthorized"
export const WORKSPACE_ACCESS_ERROR_EVENT = "kinet:workspace-access-error"

export type ApiErrorParams = Record<string, unknown> | null

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly params: ApiErrorParams
  readonly requestId: string | null

  constructor(
    status: number,
    code: string,
    params: ApiErrorParams = null,
    requestId: string | null = null
  ) {
    super(code)
    this.name = "ApiError"
    this.status = status
    this.code = code
    this.params = params
    this.requestId = requestId
  }
}

function apiBase(): string {
  // Không cấu hình VITE_API_URL thì gọi cùng origin (prod qua Caddy: /api → API).
  const base = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "")
  return `${base}${API_PATH}`
}

const FALLBACK_CODES: Record<number, string> = {
  401: "UNAUTHENTICATED",
  403: "FORBIDDEN",
  404: "NOT_FOUND",
  409: "CONFLICT",
  422: "VALIDATION_FAILED",
}

function fallbackCode(status: number): string {
  if (FALLBACK_CODES[status]) return FALLBACK_CODES[status]
  return status >= 500 ? "INTERNAL_ERROR" : "UNKNOWN"
}

type ErrorPayload = {
  code?: unknown
  params?: unknown
  request_id?: unknown
}

function readErrorPayload(body: unknown): ErrorPayload | null {
  if (!body || typeof body !== "object" || !("error" in body)) return null
  const error = (body as { error?: unknown }).error
  return error && typeof error === "object" ? (error as ErrorPayload) : null
}

function notifyUnauthorized(code: string) {
  if (typeof window === "undefined") return
  window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT, { detail: { code } }))
}

function notifyWorkspaceAccessError(path: string, status: number) {
  if (
    typeof window !== "undefined" &&
    path.startsWith("/workspaces/") &&
    (status === 403 || status === 404)
  ) {
    window.dispatchEvent(new Event(WORKSPACE_ACCESS_ERROR_EVENT))
  }
}

function isJsonBody(body: BodyInit | null | undefined): boolean {
  if (typeof body !== "string") return false
  try {
    JSON.parse(body)
    return true
  } catch {
    return false
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (isJsonBody(init.body) && !headers.has("content-type")) {
    headers.set("content-type", "application/json")
  }

  const response = await fetch(`${apiBase()}${path}`, {
    ...init,
    credentials: "include",
    headers,
  })

  if (response.status === 204) return undefined as T

  const body = (await response.json().catch(() => null)) as unknown

  if (!response.ok) {
    const payload = readErrorPayload(body)
    const code =
      typeof payload?.code === "string" && payload.code
        ? payload.code
        : fallbackCode(response.status)
    const params =
      payload?.params && typeof payload.params === "object"
        ? (payload.params as Record<string, unknown>)
        : null
    const requestId = typeof payload?.request_id === "string" ? payload.request_id : null

    // K14: chỉ hết phiên thật mới chuyển trang; login sai là INVALID_CREDENTIALS.
    if (code === "UNAUTHENTICATED") notifyUnauthorized(code)
    notifyWorkspaceAccessError(path, response.status)

    throw new ApiError(response.status, code, params, requestId)
  }

  return body as T
}
