import type { PropsWithChildren } from "react"
import { act, cleanup, renderHook } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { afterEach, describe, expect, it, vi } from "vitest"

const apiMocks = vi.hoisted(() => ({
  listMembers: vi.fn(),
  removeMember: vi.fn(),
  removeProjectOverride: vi.fn(),
  updateMember: vi.fn(),
  updateProjectMember: vi.fn(),
}))

vi.mock("@/api/endpoints/members", () => ({
  inviteMember: vi.fn(),
  listMembers: apiMocks.listMembers,
  removeMember: apiMocks.removeMember,
  resendMemberInvite: vi.fn(),
  updateMember: apiMocks.updateMember,
}))

vi.mock("@/api/endpoints/projects", () => ({
  createProject: vi.fn(),
  getProject: vi.fn(),
  listAssignableRoles: vi.fn(),
  listProjectMembers: vi.fn(),
  listProjects: vi.fn(),
  removeProjectOverride: apiMocks.removeProjectOverride,
  updateProject: vi.fn(),
  updateProjectMember: apiMocks.updateProjectMember,
}))

import { ApiError } from "@/api/client"
import { queryKeys } from "@/api/query-keys"
import {
  useMembers,
  useRemoveMember,
  useUpdateMember,
} from "@/features/members/hooks/use-members"
import {
  useRemoveProjectOverride,
  useUpdateProjectMember,
} from "@/hooks/use-projects"

afterEach(cleanup)

afterEach(() => {
  vi.useRealTimers()
  vi.clearAllMocks()
})

function createWrapper(queryClient: QueryClient) {
  return function Wrapper({ children }: PropsWithChildren) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  }
}

function createQueryClient() {
  const queryClient = new QueryClient({
    defaultOptions: { mutations: { retry: false } },
  })
  queryClient.setQueryData(queryKeys.workspaceMembers("acme"), { items: [] })
  return queryClient
}

describe("useMembers invitation polling", () => {
  it("refetches while an invitation is sending, then stops", async () => {
    vi.useFakeTimers()
    apiMocks.listMembers
      .mockResolvedValueOnce({
        items: [
          {
            can: { delete: false, resend_invite: false, update: false },
            email: "member@example.com",
            invite: { expires_at: null, sent_at: null, status: "sending" },
            name: "Member",
            projects: [],
            status: "invited",
            user_id: "member",
          },
        ],
        next_cursor: null,
      })
      .mockResolvedValueOnce({ items: [], next_cursor: null })
    const queryClient = createQueryClient()

    renderHook(() => useMembers("acme"), { wrapper: createWrapper(queryClient) })
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })
    expect(apiMocks.listMembers).toHaveBeenCalledTimes(1)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(3000)
    })
    expect(apiMocks.listMembers).toHaveBeenCalledTimes(2)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(6000)
    })
    expect(apiMocks.listMembers).toHaveBeenCalledTimes(2)
    queryClient.clear()
  })

  it("does not poll when no invitation is sending", async () => {
    vi.useFakeTimers()
    apiMocks.listMembers.mockResolvedValue({
      items: [],
      next_cursor: null,
    })
    const queryClient = createQueryClient()

    renderHook(() => useMembers("acme"), { wrapper: createWrapper(queryClient) })
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
      await vi.advanceTimersByTimeAsync(6000)
    })

    expect(apiMocks.listMembers).toHaveBeenCalledTimes(1)
    queryClient.clear()
  })
})

async function expectMembersInvalidated(
  queryClient: QueryClient,
  mutation: () => Promise<unknown>,
) {
  await act(async () => {
    await expect(mutation()).rejects.toBeInstanceOf(ApiError)
  })
  expect(queryClient.getQueryState(queryKeys.workspaceMembers("acme"))?.isInvalidated).toBe(true)
}

describe("member access mutations on NOT_FOUND (S5)", () => {
  it("invalidates members after a missing workspace role target", async () => {
    apiMocks.updateMember.mockRejectedValue(new ApiError(404, "NOT_FOUND", {}))
    const queryClient = createQueryClient()
    const { result } = renderHook(() => useUpdateMember("acme"), {
      wrapper: createWrapper(queryClient),
    })

    await expectMembersInvalidated(queryClient, () =>
      result.current.mutateAsync({ userId: "member", roleId: null }),
    )
    queryClient.clear()
  })

  it("invalidates members after a missing member is revoked", async () => {
    apiMocks.removeMember.mockRejectedValue(new ApiError(404, "NOT_FOUND", {}))
    const queryClient = createQueryClient()
    const { result } = renderHook(() => useRemoveMember("acme"), {
      wrapper: createWrapper(queryClient),
    })

    await expectMembersInvalidated(queryClient, () => result.current.mutateAsync("member"))
    queryClient.clear()
  })

  it("invalidates members after a missing project role target", async () => {
    apiMocks.updateProjectMember.mockRejectedValue(new ApiError(404, "NOT_FOUND", {}))
    const queryClient = createQueryClient()
    const { result } = renderHook(() => useUpdateProjectMember("acme", "WEB"), {
      wrapper: createWrapper(queryClient),
    })

    await expectMembersInvalidated(queryClient, () =>
      result.current.mutateAsync({ userId: "member", roleId: "role" }),
    )
    queryClient.clear()
  })

  it("invalidates members after a missing project override is removed", async () => {
    apiMocks.removeProjectOverride.mockRejectedValue(new ApiError(404, "NOT_FOUND", {}))
    const queryClient = createQueryClient()
    const { result } = renderHook(() => useRemoveProjectOverride("acme", "WEB"), {
      wrapper: createWrapper(queryClient),
    })

    await expectMembersInvalidated(queryClient, () => result.current.mutateAsync("member"))
    queryClient.clear()
  })
})
