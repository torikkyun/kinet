import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { listWorkspaces } from "@/api/endpoints/workspaces"

function jsonResponse(body: unknown) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "content-type": "application/json" },
  })
}

describe("listWorkspaces (S5)", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_API_URL", "")
  })

  afterEach(() => {
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
  })

  it("gộp mọi trang và gửi cursor của trang trước", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse({ items: [{ slug: "w1" }], next_cursor: "next/cursor" })
      )
      .mockResolvedValueOnce(
        jsonResponse({ items: [{ slug: "w2" }], next_cursor: null })
      )
    vi.stubGlobal("fetch", fetchMock)

    const result = await listWorkspaces()

    expect(result.items.map((item) => item.slug)).toEqual(["w1", "w2"])
    expect(result.next_cursor).toBeNull()

    const urls = fetchMock.mock.calls.map((call) => call[0] as string)
    expect(urls[0]).toBe("/api/v1/workspaces?limit=200")
    expect(urls[1]).toContain("cursor=next%2Fcursor")
  })
})
