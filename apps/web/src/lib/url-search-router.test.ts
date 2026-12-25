import { createMemoryHistory, createRootRoute, createRoute, createRouter } from "@tanstack/react-router"
import { describe, expect, it } from "vitest"

import { validateAuditSearch } from "@/features/audit/audit-utils"
import { validateArchivedSearch, validateQuerySearch, validateRoleSearch } from "@/lib/url-search"

// Goes through the real router: it parses the query like the app does and merges the validator result.
async function searchAt(
  url: string,
  validateSearch: (search: Record<string, unknown>) => object,
) {
  const root = createRootRoute()
  const route = createRoute({
    getParentRoute: () => root,
    path: "/w/$workspaceSlug/members",
    validateSearch,
  })
  const router = createRouter({
    routeTree: root.addChildren([route]),
    history: createMemoryHistory({ initialEntries: [url] }),
  })
  await router.load()
  return (router.state.matches.at(-1)?.search ?? {}) as Record<string, unknown>
}

describe("URL search through the router", () => {
  it.each(["/w/acme/members?q=123", "/w/acme/members?q=true", "/w/acme/members?q=%5B1%5D"])(
    "drops a non-string q from %s",
    async (url) => {
      const search = await searchAt(url, validateQuerySearch)
      expect(search.q).toBeUndefined()
    },
  )

  it("keeps a string q typed as text", async () => {
    expect((await searchAt("/w/acme/members?q=linh", validateQuerySearch)).q).toBe("linh")
  })

  it.each(["/w/acme/members?role=123", "/w/acme/members?role=true"])(
    "drops a non-string role from %s",
    async (url) => {
      expect((await searchAt(url, validateRoleSearch)).role).toBeUndefined()
    },
  )

  it("drops a non-true archived value", async () => {
    expect((await searchAt("/w/acme/members?archived=1", validateArchivedSearch)).archived).toBeUndefined()
  })

  it("drops bad audit values without the router keeping the raw ones", async () => {
    const search = await searchAt("/w/acme/members?actor_type=robot&from=2026-13-40&project=7", validateAuditSearch)
    expect(search.actor_type).toBeUndefined()
    expect(search.from).toBeUndefined()
    expect(search.project).toBeUndefined()
  })
})
