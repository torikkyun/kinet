import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { ApiError, UNAUTHORIZED_EVENT, WORKSPACE_ACCESS_ERROR_EVENT, api, apiBlob } from "@/api/client"

function jsonResponse(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  })
}

describe("api client", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_API_URL", "https://api.test")
  })

  afterEach(() => {
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
    window.removeEventListener(UNAUTHORIZED_EVENT, listener)
    window.removeEventListener(WORKSPACE_ACCESS_ERROR_EVENT, listener)
    listener.mockReset()
  })

  const listener = vi.fn()

  it("ghép base /api/v1, gửi cookie và không gắn token", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, { status: "ok" }))
    vi.stubGlobal("fetch", fetchMock)

    await expect(api<{ status: string }>("/health")).resolves.toEqual({
      status: "ok"
    })

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    const headers = new Headers(init.headers)
    expect(url).toBe("https://api.test/api/v1/health")
    expect(init.credentials).toBe("include")
    expect(headers.get("authorization")).toBeNull()
    expect(headers.get("content-type")).toBeNull()
  })

  it("dùng base cùng origin khi không cấu hình VITE_API_URL", async () => {
    vi.stubEnv("VITE_API_URL", "")
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, { status: "ok" }))
    vi.stubGlobal("fetch", fetchMock)

    await api("/health")

    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/health")
  })

  it("gắn content-type JSON khi body là chuỗi JSON", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, {}))
    vi.stubGlobal("fetch", fetchMock)

    await api("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email: "a@b.c" })
    })

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(new Headers(init.headers).get("content-type")).toBe("application/json")
  })

  it("không gắn content-type cho FormData, Blob và chuỗi không phải JSON", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, {}))
    vi.stubGlobal("fetch", fetchMock)

    const form = new FormData()
    form.set("file", new Blob(["x"]), "x.txt")
    await api("/upload", { method: "POST", body: form })
    await api("/upload", {
      method: "POST",
      body: new Blob(['{"a":1}'], { type: "application/json" }),
    })
    await api("/raw", { method: "POST", body: "not-json" })

    expect(fetchMock).toHaveBeenCalledTimes(3)
    for (const [, init] of fetchMock.mock.calls as [string, RequestInit][]) {
      expect(new Headers(init.headers).has("content-type")).toBe(false)
    }
  })

  it("parse lỗi {error: {code, params, request_id}} thành ApiError", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(422, {
        error: {
          code: "VALIDATION_FAILED",
          params: { errors: [{ loc: ["body", "email"], type: "missing" }] },
          request_id: "req-1",
        },
      })
    )
    vi.stubGlobal("fetch", fetchMock)

    const caught = await api("/auth/login", {
      method: "POST",
      body: "{}"
    }).catch((error) => error)

    expect(caught).toBeInstanceOf(ApiError)
    expect(caught).toMatchObject({
      status: 422,
      code: "VALIDATION_FAILED",
      requestId: "req-1",
      params: { errors: [{ loc: ["body", "email"], type: "missing" }] },
    })
  })

  it("dùng mã lỗi dự phòng khi body không đúng định dạng", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("oops", { status: 404 }))
    vi.stubGlobal("fetch", fetchMock)

    await expect(api("/missing")).rejects.toMatchObject({
      status: 404,
      code: "NOT_FOUND",
      params: null,
      requestId: null,
    })
  })

  it("phát sự kiện unauthorized khi 401", async () => {
    window.addEventListener(UNAUTHORIZED_EVENT, listener)
    const fetchMock = vi
      .fn()
      .mockResolvedValue(jsonResponse(401, { error: { code: "UNAUTHENTICATED" } }))
    vi.stubGlobal("fetch", fetchMock)

    await expect(api("/auth/me")).rejects.toMatchObject({
      status: 401,
      code: "UNAUTHENTICATED",
    })

    expect(listener).toHaveBeenCalledTimes(1)
    const event = listener.mock.calls[0][0] as CustomEvent<{ code: string }>
    expect(event.detail).toEqual({ code: "UNAUTHENTICATED" })
  })

  it.each([403, 404])(
    "phát sự kiện làm mới workspace khi route workspace trả %s",
    async (status) => {
      window.addEventListener(WORKSPACE_ACCESS_ERROR_EVENT, listener)
      vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(jsonResponse(status, { error: { code: "NOT_FOUND" } }))
      )

      await expect(api("/workspaces/acme/projects/alpha")).rejects.toBeInstanceOf(ApiError)

      expect(listener).toHaveBeenCalledTimes(1)
    }
  )

  it("does not refresh workspace state for non-workspace routes", async () => {
    window.addEventListener(WORKSPACE_ACCESS_ERROR_EVENT, listener)
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(jsonResponse(404, { error: { code: "NOT_FOUND" } }))
    )

    await expect(api("/me")).rejects.toBeInstanceOf(ApiError)

    expect(listener).not.toHaveBeenCalled()
  })

  it("không phát sự kiện khi đăng nhập sai (INVALID_CREDENTIALS, K14)", async () => {
    window.addEventListener(UNAUTHORIZED_EVENT, listener)
    const fetchMock = vi
      .fn()
      .mockResolvedValue(jsonResponse(401, { error: { code: "INVALID_CREDENTIALS" } }))
    vi.stubGlobal("fetch", fetchMock)

    await expect(
      api("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: "a@b.c", password: "x" })
      })
    ).rejects.toMatchObject({ status: 401, code: "INVALID_CREDENTIALS" })

    expect(listener).not.toHaveBeenCalled()
    window.removeEventListener(UNAUTHORIZED_EVENT, listener)
  })

  it.each([
    { status: 403, code: "FORBIDDEN" },
    { status: 422, code: "VALIDATION_FAILED" },
  ])("không phát sự kiện unauthorized khi $status", async ({ status, code }) => {
    const unauthorized = vi.fn()
    window.addEventListener(UNAUTHORIZED_EVENT, unauthorized)
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(status, { error: { code } }))
    vi.stubGlobal("fetch", fetchMock)

    await expect(api("/protected")).rejects.toMatchObject({ status, code })

    expect(unauthorized).not.toHaveBeenCalled()
    window.removeEventListener(UNAUTHORIZED_EVENT, unauthorized)
  })

  it("trả undefined với 204", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 204 })))

    await expect(api("/nothing")).resolves.toBeUndefined()
  })
})

describe("api blob", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_API_URL", "https://api.test")
  })

  afterEach(() => {
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
    window.removeEventListener(UNAUTHORIZED_EVENT, listener)
    window.removeEventListener(WORKSPACE_ACCESS_ERROR_EVENT, listener)
    listener.mockReset()
  })

  const listener = vi.fn()

  it("giữ nguyên byte của server, kể cả BOM", async () => {
    const bytes = new Uint8Array([0xef, 0xbb, 0xbf, 0x69, 0x64, 0x0a])
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(bytes, { headers: { "content-type": "text/csv; charset=utf-8" } }))
    )

    const blob = await apiBlob("/audit-logs.csv")

    expect(new Uint8Array(await blob.arrayBuffer())).toEqual(bytes)
  })

  it("gửi cookie và không gắn content-type JSON", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("x"))
    vi.stubGlobal("fetch", fetchMock)

    await apiBlob("/workspaces/acme/audit-logs.csv?actor_type=user")

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe("https://api.test/api/v1/workspaces/acme/audit-logs.csv?actor_type=user")
    expect(init.credentials).toBe("include")
    expect(new Headers(init.headers).get("content-type")).toBeNull()
  })

  it("parse lỗi JSON trước khi gửi thành ApiError và phát sự kiện 401", async () => {
    window.addEventListener(UNAUTHORIZED_EVENT, listener)
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(jsonResponse(401, { error: { code: "UNAUTHENTICATED" } }))
    )

    await expect(apiBlob("/audit-logs.csv")).rejects.toMatchObject({
      status: 401,
      code: "UNAUTHENTICATED",
    })
    expect(listener).toHaveBeenCalledTimes(1)
  })

  it("ném ApiError 404 và phát sự kiện làm mới workspace", async () => {
    window.addEventListener(WORKSPACE_ACCESS_ERROR_EVENT, listener)
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(jsonResponse(404, { error: { code: "NOT_FOUND" } }))
    )

    await expect(apiBlob("/workspaces/acme/audit-logs.csv")).rejects.toBeInstanceOf(ApiError)
    expect(listener).toHaveBeenCalledTimes(1)
  })

  it("ném lỗi khi body đứt giữa chừng, không trả blob thiếu", async () => {
    const broken = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode("id,occurred_at\n"))
        controller.error(new TypeError("network error"))
      },
    })
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(broken, { status: 200 })))

    await expect(apiBlob("/audit-logs.csv")).rejects.toThrow()
  })
})
