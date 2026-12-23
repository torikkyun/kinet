import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { QueryClient } from "@tanstack/react-query"

import { ApiError } from "@/api/client"
import type { components } from "@/api/schema.gen"
import {
  archiveProject,
  createProject,
  getProject,
  listAssignableRoles,
  listProjectMembers,
  listProjects,
  removeProjectOverride,
  unarchiveProject,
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

export function useProjects(
  workspaceSlug: string,
  enabled = true,
  includeArchived = false,
) {
  return useQuery({
    queryKey: queryKeys.projectList(workspaceSlug, includeArchived),
    queryFn: () => listProjects(workspaceSlug, includeArchived),
    enabled,
  })
}

function invalidateProjectLists(
  queryClient: QueryClient,
  workspaceSlug: string,
) {
  return Promise.all([
    queryClient.invalidateQueries({
      queryKey: queryKeys.projectList(workspaceSlug, false),
      exact: true,
    }),
    queryClient.invalidateQueries({
      queryKey: queryKeys.projectList(workspaceSlug, true),
      exact: true,
    }),
  ])
}

function invalidateProjectArchiveQueries(
  queryClient: QueryClient,
  workspaceSlug: string,
  projectKey: string,
) {
  return Promise.all([
    queryClient.invalidateQueries({ queryKey: queryKeys.workspaces, exact: true }),
    queryClient.invalidateQueries({ queryKey: queryKeys.godWorkspaces, exact: true }),
    invalidateProjectLists(queryClient, workspaceSlug),
    queryClient.invalidateQueries({
      queryKey: queryKeys.project(workspaceSlug, projectKey),
      exact: true,
    }),
  ])
}

function invalidateProjectArchiveQueriesOnArchived(
  queryClient: QueryClient,
  workspaceSlug: string,
  projectKey: string,
  error: unknown,
) {
  if (error instanceof ApiError && error.status === 409 && error.code === "ARCHIVED") {
    return invalidateProjectArchiveQueries(queryClient, workspaceSlug, projectKey)
  }
}

export function useCreateProject(workspaceSlug: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (input: ProjectCreate) => createProject(workspaceSlug, input),
    onSuccess: () => invalidateProjectLists(queryClient, workspaceSlug),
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
      return invalidateProjectLists(queryClient, workspaceSlug)
    },
  })
}

export function useArchiveProject(workspaceSlug: string, projectKey: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () => archiveProject(workspaceSlug, projectKey),
    onSuccess: () =>
      invalidateProjectArchiveQueries(queryClient, workspaceSlug, projectKey),
    onError: (error) =>
      invalidateProjectArchiveQueriesOnArchived(
        queryClient,
        workspaceSlug,
        projectKey,
        error,
      ),
  })
}

export function useUnarchiveProject(workspaceSlug: string, projectKey: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () => unarchiveProject(workspaceSlug, projectKey),
    onSuccess: () =>
      invalidateProjectArchiveQueries(queryClient, workspaceSlug, projectKey),
    onError: (error) =>
      invalidateProjectArchiveQueriesOnArchived(
        queryClient,
        workspaceSlug,
        projectKey,
        error,
      ),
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
