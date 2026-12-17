import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  cloneRole: vi.fn(),
  createRole: vi.fn(),
  deleteRole: vi.fn(),
  listPermissionCatalog: vi.fn(),
  listRoles: vi.fn(),
  replaceRoleGrants: vi.fn(),
  updateRole: vi.fn(),
}));

vi.mock("@/api/endpoints/roles", () => apiMocks);

import { ApiError } from "@/api/client";
import { queryKeys } from "@/api/query-keys";
import { useCreateRole } from "@/features/roles/hooks/use-roles";

function createQueryClient() {
  return new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
}

describe("role mutations", () => {
  it("invalidates role-dependent workspace and member caches on success", async () => {
    apiMocks.createRole.mockResolvedValue({ id: "role-new" });
    const queryClient = createQueryClient();
    const keys = [
      queryKeys.workspaceRoles("acme"),
      queryKeys.assignableRoles("acme"),
      queryKeys.assignableRoles("acme", "WEB"),
      queryKeys.workspaceMembers("acme"),
      queryKeys.projectMembers("acme", "WEB"),
      queryKeys.workspaces,
      queryKeys.workspace("acme"),
    ];
    for (const key of keys) queryClient.setQueryData(key, []);

    const { result } = renderHook(() => useCreateRole("acme"), {
      wrapper: ({ children }) => (
        <QueryClientProvider client={queryClient}>
          {children}
        </QueryClientProvider>
      ),
    });

    await act(async () => {
      await result.current.mutateAsync({ name: "Analyst" });
    });

    expect(apiMocks.createRole).toHaveBeenCalledWith("acme", {
      name: "Analyst",
    });
    for (const key of keys) {
      expect(queryClient.getQueryState(key)?.isInvalidated).toBe(true);
    }
    queryClient.clear();
  });

  it("refreshes the role list after a target disappears", async () => {
    apiMocks.createRole.mockRejectedValue(new ApiError(404, "NOT_FOUND"));
    const queryClient = createQueryClient();
    const rolesKey = queryKeys.workspaceRoles("acme");
    queryClient.setQueryData(rolesKey, []);

    const { result } = renderHook(() => useCreateRole("acme"), {
      wrapper: ({ children }) => (
        <QueryClientProvider client={queryClient}>
          {children}
        </QueryClientProvider>
      ),
    });

    await act(async () => {
      await expect(
        result.current.mutateAsync({ name: "Analyst" }),
      ).rejects.toMatchObject({ code: "NOT_FOUND" });
    });

    expect(queryClient.getQueryState(rolesKey)?.isInvalidated).toBe(true);
    queryClient.clear();
  });

  it.each([
    ["ARCHIVED", new ApiError(409, "ARCHIVED")],
    ["403", new ApiError(403, "FORBIDDEN")],
  ])("invalidates only the workspace list after %s", async (_label, error) => {
    apiMocks.createRole.mockRejectedValue(error);
    const queryClient = createQueryClient();
    const workspacesKey = queryKeys.workspaces;
    const workspaceKey = queryKeys.workspace("acme");
    queryClient.setQueryData(workspacesKey, []);
    queryClient.setQueryData(workspaceKey, {});

    const { result } = renderHook(() => useCreateRole("acme"), {
      wrapper: ({ children }) => (
        <QueryClientProvider client={queryClient}>
          {children}
        </QueryClientProvider>
      ),
    });

    await act(async () => {
      await expect(
        result.current.mutateAsync({ name: "Analyst" }),
      ).rejects.toBe(error);
    });

    expect(queryClient.getQueryState(workspacesKey)?.isInvalidated).toBe(true);
    expect(queryClient.getQueryState(workspaceKey)?.isInvalidated).toBe(false);
    queryClient.clear();
  });
});
