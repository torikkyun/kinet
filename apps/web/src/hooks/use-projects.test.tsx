import type { PropsWithChildren } from "react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { act, renderHook } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

const apiMocks = vi.hoisted(() => ({
  archiveProject: vi.fn(),
  createProject: vi.fn(),
  getProject: vi.fn(),
  listAssignableRoles: vi.fn(),
  listProjectMembers: vi.fn(),
  listProjects: vi.fn(),
  removeProjectOverride: vi.fn(),
  unarchiveProject: vi.fn(),
  updateProject: vi.fn(),
  updateProjectMember: vi.fn(),
}))

vi.mock("@/api/endpoints/projects", () => apiMocks)

import { ApiError } from "@/api/client"
import { queryKeys } from "@/api/query-keys"
import {
  useArchiveProject,
  useCreateProject,
  useProjects,
  useUnarchiveProject,
  useUpdateProject,
} from "@/hooks/use-projects"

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
    queryKeys.projectList("acme", false),
    queryKeys.projectList("acme", true),
    queryKeys.project("acme", "WEB"),
    queryKeys.projectList("other", false),
    queryKeys.projectList("other", true),
    queryKeys.project("acme", "OTHER"),
  ] as const
  for (const key of keys) queryClient.setQueryData(key, "cached")
  return keys
}

function expectProjectArchiveInvalidated(
  queryClient: QueryClient,
  keys: ReadonlyArray<readonly unknown[]>,
) {
  for (const key of keys.slice(0, 5)) {
    expect(queryClient.getQueryState(key)?.isInvalidated).toBe(true)
  }
  for (const key of keys.slice(5)) {
    expect(queryClient.getQueryState(key)?.isInvalidated).toBe(false)
  }
}

afterEach(() => {
  vi.clearAllMocks()
})

describe("project archive mutations", () => {
  it.each([
    ["archive", useArchiveProject, apiMocks.archiveProject],
    ["unarchive", useUnarchiveProject, apiMocks.unarchiveProject],
  ] as const)(
    "%s refreshes both project list modes, project detail and workspace lists",
    async (_label, useMutationHook, endpoint) => {
      endpoint.mockResolvedValue({ key: "WEB" })
      const queryClient = createQueryClient()
      const keys = seedKeys(queryClient)
      const { result } = renderHook(() => useMutationHook("acme", "WEB"), {
        wrapper: createWrapper(queryClient),
      })

      await act(async () => {
        await result.current.mutateAsync()
      })

      expect(endpoint).toHaveBeenCalledWith("acme", "WEB")
      expectProjectArchiveInvalidated(queryClient, keys)
      queryClient.clear()
    },
  )

  it.each([
    ["archive", useArchiveProject, apiMocks.archiveProject],
    ["unarchive", useUnarchiveProject, apiMocks.unarchiveProject],
  ] as const)(
    "%s refreshes project data after a 409 ARCHIVED error and exposes the error",
    async (_label, useMutationHook, endpoint) => {
      const error = new ApiError(409, "ARCHIVED")
      endpoint.mockRejectedValue(error)
      const queryClient = createQueryClient()
      const keys = seedKeys(queryClient)
      const { result } = renderHook(() => useMutationHook("acme", "WEB"), {
        wrapper: createWrapper(queryClient),
      })

      await act(async () => {
        await expect(result.current.mutateAsync()).rejects.toBe(error)
      })

      expectProjectArchiveInvalidated(queryClient, keys)
      queryClient.clear()
    },
  )

  it("does not refresh data for other errors", async () => {
    apiMocks.archiveProject.mockRejectedValue(new ApiError(409, "CONFLICT"))
    const queryClient = createQueryClient()
    const keys = seedKeys(queryClient)
    const { result } = renderHook(() => useArchiveProject("acme", "WEB"), {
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

  function expectListsInvalidatedWithoutTouchingOtherProjects(
    queryClient: QueryClient,
    keys: ReadonlyArray<readonly unknown[]>,
  ) {
    expect(queryClient.getQueryState(queryKeys.projectList("acme", false))?.isInvalidated)
      .toBe(true)
    expect(queryClient.getQueryState(queryKeys.projectList("acme", true))?.isInvalidated)
      .toBe(true)
    expect(queryClient.getQueryState(queryKeys.project("acme", "OTHER"))?.isInvalidated)
      .toBe(false)
    expect(queryClient.getQueryState(keys[5])?.isInvalidated).toBe(false)
    expect(queryClient.getQueryState(keys[6])?.isInvalidated).toBe(false)
  }

  it("invalidates both project list modes after creating a project", async () => {
    apiMocks.createProject.mockResolvedValue({ key: "NEW", name: "New" })
    const queryClient = createQueryClient()
    const keys = seedKeys(queryClient)
    const { result } = renderHook(() => useCreateProject("acme"), {
      wrapper: createWrapper(queryClient),
    })

    await act(async () => {
      await result.current.mutateAsync({ name: "New", key: "NEW" })
    })

    expectListsInvalidatedWithoutTouchingOtherProjects(queryClient, keys)
    queryClient.clear()
  })

  it("invalidates both project list modes after updating a project", async () => {
    apiMocks.updateProject.mockResolvedValue({ key: "WEB", name: "Renamed" })
    const queryClient = createQueryClient()
    const keys = seedKeys(queryClient)
    const { result } = renderHook(() => useUpdateProject("acme", "WEB"), {
      wrapper: createWrapper(queryClient),
    })

    await act(async () => {
      await result.current.mutateAsync({ name: "Renamed" })
    })

    expectListsInvalidatedWithoutTouchingOtherProjects(queryClient, keys)
    queryClient.clear()
  })

  it("loads each project list mode with its own cache key and include_archived flag", async () => {
    apiMocks.listProjects.mockResolvedValue({ items: [], next_cursor: null })
    const queryClient = createQueryClient()

    const active = renderHook(() => useProjects("acme", true, false), {
      wrapper: createWrapper(queryClient),
    })
    await act(async () => {
      await active.result.current.refetch()
    })
    const archived = renderHook(() => useProjects("acme", true, true), {
      wrapper: createWrapper(queryClient),
    })
    await act(async () => {
      await archived.result.current.refetch()
    })

    expect(apiMocks.listProjects).toHaveBeenNthCalledWith(1, "acme", false)
    expect(apiMocks.listProjects).toHaveBeenNthCalledWith(2, "acme", true)
    expect(
      queryClient.getQueryData(queryKeys.projectList("acme", false)),
    ).toEqual({ items: [], next_cursor: null })
    expect(
      queryClient.getQueryData(queryKeys.projectList("acme", true)),
    ).toEqual({ items: [], next_cursor: null })
    queryClient.clear()
  })
})
