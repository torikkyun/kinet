import { afterEach, describe, expect, it, vi } from "vitest"

import {
  archiveProject,
  listAssignableRoles,
  listProjects,
  removeProjectOverride,
  unarchiveProject,
  updateProject,
  updateProjectMember,
} from "@/api/endpoints/projects"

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

  it("includes archived projects when requested", async () => {
    vi.stubEnv("VITE_API_URL", "https://api.test")
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [], next_cursor: null }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    )
    vi.stubGlobal("fetch", fetchMock)

    await listProjects("acme", true)

    expect(fetchMock.mock.calls[0][0]).toBe(
      "https://api.test/api/v1/workspaces/acme/projects?limit=200&include_archived=true",
    )
  })

  it("uses the project patch and override endpoints with their expected payloads", async () => {
    vi.stubEnv("VITE_API_URL", "https://api.test")
    const calls: { url: string; method: string; body: string | null }[] = []
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        calls.push({
          url: input.toString(),
          method: init?.method ?? "GET",
          body: typeof init?.body === "string" ? init.body : null,
        })
        if (init?.method === "DELETE") return new Response(null, { status: 204 })
        return new Response(JSON.stringify({ items: [], next_cursor: null }), {
          status: 200,
          headers: { "content-type": "application/json" },
        })
      }),
    )

    await updateProject("acme", "ALPHA", { description: null, start_date: null })
    await updateProjectMember("acme", "ALPHA", "user-id", { role_id: "role-id" })
    await removeProjectOverride("acme", "ALPHA", "user-id")
    await listAssignableRoles("acme", "ALPHA")

    expect(calls).toEqual([
      {
        url: "https://api.test/api/v1/workspaces/acme/projects/ALPHA",
        method: "PATCH",
        body: JSON.stringify({ description: null, start_date: null }),
      },
      {
        url: "https://api.test/api/v1/workspaces/acme/projects/ALPHA/members/user-id",
        method: "PUT",
        body: JSON.stringify({ role_id: "role-id" }),
      },
      {
        url: "https://api.test/api/v1/workspaces/acme/projects/ALPHA/members/user-id",
        method: "DELETE",
        body: null,
      },
      {
        url: "https://api.test/api/v1/workspaces/acme/assignable-roles?limit=200&project=ALPHA",
        method: "GET",
        body: null,
      },
    ])
  })

  it("archives and unarchives a project with empty POST requests", async () => {
    vi.stubEnv("VITE_API_URL", "https://api.test")
    const calls: { url: string; method: string; body: string | null }[] = []
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        calls.push({
          url: input.toString(),
          method: init?.method ?? "GET",
          body: typeof init?.body === "string" ? init.body : null,
        })
        return new Response(JSON.stringify({}), {
          status: 200,
          headers: { "content-type": "application/json" },
        })
      }),
    )

    await archiveProject("acme", "ALPHA")
    await unarchiveProject("acme", "ALPHA")

    expect(calls).toEqual([
      {
        url: "https://api.test/api/v1/workspaces/acme/projects/ALPHA/archive",
        method: "POST",
        body: null,
      },
      {
        url: "https://api.test/api/v1/workspaces/acme/projects/ALPHA/unarchive",
        method: "POST",
        body: null,
      },
    ])
  })
})
