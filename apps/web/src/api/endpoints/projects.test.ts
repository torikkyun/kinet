import { afterEach, describe, expect, it, vi } from "vitest"

import { listProjects } from "@/api/endpoints/projects"

describe("project endpoints", () => {
  afterEach(() => {
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
  })

  it("loads every cursor page instead of stopping at the first page", async () => {
    vi.stubEnv("VITE_API_URL", "https://api.test")
    const urls: string[] = []
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = new URL(input.toString())
        urls.push(url.toString())
        const hasCursor = url.searchParams.has("cursor")
        const items = Array.from({ length: hasCursor ? 1 : 200 }, (_, index) => ({
          id: `${hasCursor ? "last" : "page"}-${index}`,
          key: `P${index}`,
        }))
        return new Response(
          JSON.stringify({ items, next_cursor: hasCursor ? null : "next-page" }),
          { status: 200, headers: { "content-type": "application/json" } },
        )
      }),
    )

    const projects = await listProjects("acme")

    expect(projects.items).toHaveLength(201)
    expect(projects.next_cursor).toBeNull()
    expect(urls).toEqual([
      "https://api.test/api/v1/workspaces/acme/projects?limit=200",
      "https://api.test/api/v1/workspaces/acme/projects?limit=200&cursor=next-page",
    ])
  })
})
