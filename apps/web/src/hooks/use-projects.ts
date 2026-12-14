import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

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
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: queryKeys.projectMembers(workspaceSlug, projectKey) }),
  })
}

export function useRemoveProjectOverride(workspaceSlug: string, projectKey: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (userId: string) => removeProjectOverride(workspaceSlug, projectKey, userId),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: queryKeys.projectMembers(workspaceSlug, projectKey) }),
  })
}
