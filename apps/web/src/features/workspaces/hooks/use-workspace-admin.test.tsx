import type { PropsWithChildren } from "react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { act, renderHook } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

const apiMocks = vi.hoisted(() => ({
  archiveWorkspace: vi.fn(),
  createWorkspace: vi.fn(),
  listWorkspaces: vi.fn(),
  unarchiveWorkspace: vi.fn(),
  updateWorkspace: vi.fn(),
}))

vi.mock("@/api/endpoints/workspaces", () => apiMocks)

import { ApiError } from "@/api/client"
import { queryKeys } from "@/api/query-keys"
import {
  useArchiveWorkspace,
  useCreateWorkspace,
  useUnarchiveWorkspace,
} from "@/features/workspaces/hooks/use-workspace-admin"

function createQueryClient() {
  return new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
}

function createWrapper(queryClient: QueryClient) {
  return function Wrapper({ children }: PropsWithChildren) {
    return (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    )
  }
}

function seedKeys(queryClient: QueryClient) {
  const keys = [
    queryKeys.workspaces,
    queryKeys.godWorkspaces,
    queryKeys.workspace("acme"),
    queryKeys.projects("acme"),
    queryKeys.projectList("acme", false),
    queryKeys.projectList("acme", true),
    queryKeys.project("acme", "WEB"),
    queryKeys.workspace("other"),
    ["workspaces", "other", "projects", "list", "active"],
  ] as const
  for (const key of keys) queryClient.setQueryData(key, "cached")
  return keys
}

function expectWorkspaceBranchInvalidated(
  queryClient: QueryClient,
  keys: ReadonlyArray<readonly unknown[]>,
) {
  for (const key of keys.slice(0, 7)) {
    expect(queryClient.getQueryState(key)?.isInvalidated).toBe(true)
  }
  for (const key of keys.slice(7)) {
    expect(queryClient.getQueryState(key)?.isInvalidated).toBe(false)
  }
}

afterEach(() => {
  vi.clearAllMocks()
})

describe("create workspace cache (review 14)", () => {
  it("adds the created workspace to the cached lists before they refetch", async () => {
    const queryClient = createQueryClient()
    const existing = { id: "w1", name: "Acme", slug: "acme" }
    const created = { id: "w2", name: "New", slug: "new" }
    queryClient.setQueryData(queryKeys.workspaces, { items: [existing], next_cursor: null })
    queryClient.setQueryData(queryKeys.godWorkspaces, { items: [existing], next_cursor: null })
    apiMocks.createWorkspace.mockResolvedValueOnce(created)
    apiMocks.listWorkspaces.mockRejectedValueOnce(new Error("offline"))

    const { result } = renderHook(() => useCreateWorkspace(), { wrapper: createWrapper(queryClient) })
    await act(async () => {
      await result.current.mutateAsync({ name: "New", slug: "new" })
    })

    const slugs = (key: readonly unknown[]) =>
      (queryClient.getQueryData<{ items: { slug: string }[] }>(key)?.items ?? []).map((item) => item.slug)
    expect(slugs(queryKeys.workspaces)).toEqual(["acme", "new"])
    expect(slugs(queryKeys.godWorkspaces)).toEqual(["acme", "new"])
    queryClient.clear()
  })
})

describe("workspace archive mutations", () => {
  it.each([
    ["archive", useArchiveWorkspace, apiMocks.archiveWorkspace],
    ["unarchive", useUnarchiveWorkspace, apiMocks.unarchiveWorkspace],
  ] as const)(
    "%s refreshes workspace lists and the workspace branch on success",
    async (_label, useMutationHook, endpoint) => {
      endpoint.mockResolvedValue({ slug: "acme" })
      const queryClient = createQueryClient()
      const keys = seedKeys(queryClient)
      const { result } = renderHook(() => useMutationHook("acme"), {
        wrapper: createWrapper(queryClient),
      })

      await act(async () => {
        await result.current.mutateAsync()
      })

      expect(endpoint).toHaveBeenCalledWith("acme")
      expectWorkspaceBranchInvalidated(queryClient, keys)
      queryClient.clear()
    },
  )

  it.each([
    ["archive", useArchiveWorkspace, apiMocks.archiveWorkspace],
    ["unarchive", useUnarchiveWorkspace, apiMocks.unarchiveWorkspace],
  ] as const)(
    "%s refreshes the same data after a 409 ARCHIVED error and exposes the error",
    async (_label, useMutationHook, endpoint) => {
      const error = new ApiError(409, "ARCHIVED")
      endpoint.mockRejectedValue(error)
      const queryClient = createQueryClient()
      const keys = seedKeys(queryClient)
      const { result } = renderHook(() => useMutationHook("acme"), {
        wrapper: createWrapper(queryClient),
      })

      await act(async () => {
        await expect(result.current.mutateAsync()).rejects.toBe(error)
      })

      expectWorkspaceBranchInvalidated(queryClient, keys)
      queryClient.clear()
    },
  )

  it("does not refresh data for other errors", async () => {
    apiMocks.archiveWorkspace.mockRejectedValue(new ApiError(409, "CONFLICT"))
    const queryClient = createQueryClient()
    const keys = seedKeys(queryClient)
    const { result } = renderHook(() => useArchiveWorkspace("acme"), {
      wrapper: createWrapper(queryClient),
    })

    await act(async () => {
      await expect(result.current.mutateAsync()).rejects.toMatchObject({
        code: "CONFLICT",
      })
    })

    for (const key of keys) {
      expect(queryClient.getQueryState(key)?.isInvalidated).toBe(false)
    }
    queryClient.clear()
  })
})
