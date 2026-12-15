import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { QueryClient } from "@tanstack/react-query"

import { ApiError } from "@/api/client"
import type { components } from "@/api/schema.gen"
import {
  createProject,
  getProject,
  listAssignableRoles,
  listProjectMembers,
  listProjects,
  removeProjectOverride,
  updateProject,
  updateProjectMember,
  type ProjectCreate,
  type ProjectUpdate,
} from "@/api/endpoints/projects"
import { queryKeys } from "@/api/query-keys"

export function invalidateMemberAccessQueries(
  queryClient: QueryClient,
  workspaceSlug: string,
  userId: string,
) {
  const isSelf =
    queryClient.getQueryData<components["schemas"]["MeRead"]>(queryKeys.me)?.id === userId

  return Promise.all([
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
    queryClient.invalidateQueries({
      predicate: ({ queryKey }) =>
        queryKey[0] === "workspaces" &&
        queryKey[1] === workspaceSlug &&
        queryKey[2] === "assignable-roles",
    }),
    ...(isSelf
      ? [
          queryClient.invalidateQueries({
            queryKey: queryKeys.workspaces,
            exact: true,
          }),
          queryClient.invalidateQueries({
            queryKey: queryKeys.workspace(workspaceSlug),
            exact: true,
          }),
          queryClient.invalidateQueries({
            queryKey: queryKeys.projects(workspaceSlug),
          }),
        ]
      : []),
  ])
}

export function invalidateMemberAccessQueriesOnNotFound(
  queryClient: QueryClient,
  workspaceSlug: string,
  userId: string,
  error: unknown,
) {
  if (error instanceof ApiError && error.status === 404) {
    return invalidateMemberAccessQueries(queryClient, workspaceSlug, userId)
  }
}

export function useProjects(workspaceSlug: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.projects(workspaceSlug),
    queryFn: () => listProjects(workspaceSlug),
    enabled,
  })
}

export function useCreateProject(workspaceSlug: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (input: ProjectCreate) => createProject(workspaceSlug, input),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: queryKeys.projects(workspaceSlug), exact: true }),
  })
}

export function useProject(workspaceSlug: string, projectKey: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.project(workspaceSlug, projectKey),
    queryFn: () => getProject(workspaceSlug, projectKey),
    enabled,
  })
}

export function useUpdateProject(workspaceSlug: string, projectKey: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (input: ProjectUpdate) => updateProject(workspaceSlug, projectKey, input),
    onSuccess: (project) => {
      queryClient.setQueryData(queryKeys.project(workspaceSlug, projectKey), project)
      return queryClient.invalidateQueries({
        queryKey: queryKeys.projects(workspaceSlug),
        exact: true,
      })
    },
  })
}

export function useProjectMembers(workspaceSlug: string, projectKey: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.projectMembers(workspaceSlug, projectKey),
    queryFn: () => listProjectMembers(workspaceSlug, projectKey),
    enabled,
  })
}

export function useAssignableRoles(
  workspaceSlug: string,
  projectKey?: string,
  enabled = true,
) {
  return useQuery({
    queryKey: queryKeys.assignableRoles(workspaceSlug, projectKey),
    queryFn: () => listAssignableRoles(workspaceSlug, projectKey),
    enabled,
  })
}

export function useUpdateProjectMember(workspaceSlug: string, projectKey: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ userId, roleId }: { userId: string; roleId: string }) =>
      updateProjectMember(workspaceSlug, projectKey, userId, { role_id: roleId }),
    onSuccess: (member) =>
      invalidateMemberAccessQueries(queryClient, workspaceSlug, member.user_id),
    onError: (error, { userId }) =>
      invalidateMemberAccessQueriesOnNotFound(queryClient, workspaceSlug, userId, error),
  })
}

export function useRemoveProjectOverride(workspaceSlug: string, projectKey: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (userId: string) => removeProjectOverride(workspaceSlug, projectKey, userId),
    onSuccess: (_data, userId) =>
      invalidateMemberAccessQueries(queryClient, workspaceSlug, userId),
    onError: (error, userId) =>
      invalidateMemberAccessQueriesOnNotFound(queryClient, workspaceSlug, userId, error),
  })
}
