import { afterEach, describe, expect, it, vi } from "vitest"

import type { ApiErrorParams } from "@/api/client"
import {
  getInstanceSettings,
  updateInstanceSettings,
} from "@/api/endpoints/instance"

const apiErrors: Array<{
  code: string
  status: number
  params: ApiErrorParams
  call: () => Promise<unknown>
}> = [
  {
    code: "UNAUTHENTICATED",
    status: 401,
    params: null,
    call: () => getInstanceSettings(),
  },
  {
    code: "NOT_FOUND",
    status: 404,
    params: null,
    call: () => getInstanceSettings(),
  },
  {
    code: "VALIDATION_FAILED",
    status: 422,
    params: { errors: [{ loc: ["body", "timezone"], type: "value_error" }] },
    call: () => updateInstanceSettings({ timezone: "Not/A_Timezone" }),
  },
]

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  })
}

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

describe("instance settings endpoints", () => {
  it("reads the instance timezone", async () => {
    vi.stubEnv("VITE_API_URL", "")
    const fetchMock = vi.fn(async () =>
      jsonResponse({ timezone: "Asia/Ho_Chi_Minh" }),
    )
    vi.stubGlobal("fetch", fetchMock)

    await expect(getInstanceSettings()).resolves.toEqual({
      timezone: "Asia/Ho_Chi_Minh",
    })
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/instance/settings",
      expect.objectContaining({ credentials: "include" }),
    )
  })

  it("sends only the timezone when updating instance settings", async () => {
    vi.stubEnv("VITE_API_URL", "")
    const fetchMock = vi.fn(async () =>
      jsonResponse({ timezone: "America/Los_Angeles" }),
    )
    vi.stubGlobal("fetch", fetchMock)

    await expect(
      updateInstanceSettings({ timezone: "America/Los_Angeles" }),
    ).resolves.toEqual({ timezone: "America/Los_Angeles" })
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/instance/settings",
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify({ timezone: "America/Los_Angeles" }),
        credentials: "include",
      }),
    )
  })

  it.each(apiErrors)(
    "preserves the $code API error from $status",
    async ({ code, status, params, call }) => {
      vi.stubEnv("VITE_API_URL", "")
      vi.stubGlobal(
        "fetch",
        vi.fn(async () => jsonResponse({ error: { code, params } }, status)),
      )

      await expect(call()).rejects.toMatchObject({ code, status, params })
    },
  )
})
