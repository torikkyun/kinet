import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { QueryClient } from "@tanstack/react-query";

import { ApiError } from "@/api/client";
import {
  cloneRole,
  createRole,
  deleteRole,
  listPermissionCatalog,
  listRoles,
  replaceRoleGrants,
  updateRole,
} from "@/api/endpoints/roles";
import type {
  RoleClone,
  RoleCreate,
  RoleGrantInput,
  RoleUpdate,
} from "@/api/endpoints/roles";
import { queryKeys } from "@/api/query-keys";

export function invalidateRoleAccessQueries(
  queryClient: QueryClient,
  workspaceSlug: string,
) {
  return Promise.all([
    queryClient.invalidateQueries({
      queryKey: queryKeys.workspaceRoles(workspaceSlug),
      exact: true,
    }),
    queryClient.invalidateQueries({
      predicate: ({ queryKey }) =>
        queryKey[0] === "workspaces" &&
        queryKey[1] === workspaceSlug &&
        queryKey[2] === "assignable-roles",
    }),
    queryClient.invalidateQueries({
      queryKey: queryKeys.workspaceMembers(workspaceSlug),
      exact: true,
    }),
    queryClient.invalidateQueries({
      predicate: ({ queryKey }) =>
        queryKey[0] === "workspaces" &&
        queryKey[1] === workspaceSlug &&
        queryKey[2] === "projects" &&
        queryKey[4] === "members",
    }),
    queryClient.invalidateQueries({ queryKey: queryKeys.workspaces }),
  ]);
}

function invalidateRoleQueriesOnError(
  queryClient: QueryClient,
  workspaceSlug: string,
  error: unknown,
) {
  if (error instanceof ApiError && error.status === 404) {
    return queryClient.invalidateQueries({
      queryKey: queryKeys.workspaceRoles(workspaceSlug),
      exact: true,
    });
  }
  if (
    error instanceof ApiError &&
    (error.status === 403 || error.code === "ARCHIVED")
  ) {
    return queryClient.invalidateQueries({
      queryKey: queryKeys.workspaces,
      exact: true,
    });
  }
}

export function useRoles(workspaceSlug: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.workspaceRoles(workspaceSlug),
    queryFn: () => listRoles(workspaceSlug),
    enabled,
  });
}

export function useCreateRole(workspaceSlug: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (input: RoleCreate) => createRole(workspaceSlug, input),
    onSuccess: () => invalidateRoleAccessQueries(queryClient, workspaceSlug),
    onError: (error) =>
      invalidateRoleQueriesOnError(queryClient, workspaceSlug, error),
  });
}

export function useUpdateRole(workspaceSlug: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ roleId, input }: { roleId: string; input: RoleUpdate }) =>
      updateRole(workspaceSlug, roleId, input),
    onSuccess: () => invalidateRoleAccessQueries(queryClient, workspaceSlug),
    onError: (error) =>
      invalidateRoleQueriesOnError(queryClient, workspaceSlug, error),
  });
}

export function useCloneRole(workspaceSlug: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      roleId,
      input,
    }: {
      roleId: string;
      input: RoleClone;
    }) => cloneRole(workspaceSlug, roleId, input),
    onSuccess: () => invalidateRoleAccessQueries(queryClient, workspaceSlug),
    onError: (error) =>
      invalidateRoleQueriesOnError(queryClient, workspaceSlug, error),
  });
}

export function useDeleteRole(workspaceSlug: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (roleId: string) => deleteRole(workspaceSlug, roleId),
    onSuccess: () => invalidateRoleAccessQueries(queryClient, workspaceSlug),
    onError: (error) =>
      invalidateRoleQueriesOnError(queryClient, workspaceSlug, error),
  });
}

export function useReplaceRoleGrants(workspaceSlug: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      roleId,
      grants,
    }: {
      roleId: string;
      grants: RoleGrantInput[];
    }) => replaceRoleGrants(workspaceSlug, roleId, grants),
    onSuccess: () => invalidateRoleAccessQueries(queryClient, workspaceSlug),
    onError: (error) =>
      invalidateRoleQueriesOnError(queryClient, workspaceSlug, error),
  });
}

export function usePermissionCatalog(enabled = true) {
  return useQuery({
    queryKey: queryKeys.permissionCatalog,
    queryFn: listPermissionCatalog,
    enabled,
  });
}
