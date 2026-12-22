import { QueryClient } from "@tanstack/react-query"
import { describe, expect, it } from "vitest"

import { queryKeys } from "@/api/query-keys"
import { invalidateMemberAccessQueries } from "@/hooks/use-projects"

function seedQueries(queryClient: QueryClient) {
  const keys = [
    queryKeys.workspaceMembers("acme"),
    queryKeys.projectMembers("acme", "P1"),
    queryKeys.projectMembers("acme", "P2"),
    queryKeys.assignableRoles("acme"),
    queryKeys.assignableRoles("acme", "P1"),
    queryKeys.workspaces,
    queryKeys.workspace("acme"),
    queryKeys.projects("acme"),
    queryKeys.projectList("acme", false),
    queryKeys.projectList("acme", true),
    queryKeys.project("acme", "P1"),
    ["workspaces", "other", "members"],
  ] as const
  for (const key of keys) queryClient.setQueryData(key, "cached")
  return keys
}

describe("invalidateMemberAccessQueries", () => {
  it("refreshes all member and assignable-role caches for a changed member", async () => {
    const queryClient = new QueryClient()
    const keys = seedQueries(queryClient)
    queryClient.setQueryData(queryKeys.me, { id: "another-user" })

    await invalidateMemberAccessQueries(queryClient, "acme", "changed-user")

    for (const key of keys.slice(0, 5)) {
      expect(queryClient.getQueryState(key)?.isInvalidated).toBe(true)
    }
    for (const key of keys.slice(5, 10)) {
      expect(queryClient.getQueryState(key)?.isInvalidated).toBe(false)
    }
    expect(queryClient.getQueryState(keys[10])?.isInvalidated).toBe(false)
  })

  it("refreshes workspace and project data when the changed member is the current user", async () => {
    const queryClient = new QueryClient()
    const keys = seedQueries(queryClient)
    queryClient.setQueryData(queryKeys.me, { id: "self" })

    await invalidateMemberAccessQueries(queryClient, "acme", "self")

    for (const key of keys.slice(0, 11)) {
      expect(queryClient.getQueryState(key)?.isInvalidated).toBe(true)
    }
    expect(queryClient.getQueryState(keys[11])?.isInvalidated).toBe(false)
  })
})
