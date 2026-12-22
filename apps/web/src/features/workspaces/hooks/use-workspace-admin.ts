import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { QueryClient } from "@tanstack/react-query"

import { ApiError } from "@/api/client"
import {
  archiveWorkspace,
  createWorkspace,
  listWorkspaces,
  unarchiveWorkspace,
  updateWorkspace,
  type WorkspaceCreate,
  type WorkspaceUpdate,
} from "@/api/endpoints/workspaces"
import { queryKeys } from "@/api/query-keys"

export function useGodWorkspaces() {
  return useQuery({
    queryKey: queryKeys.godWorkspaces,
    queryFn: () => listWorkspaces(true),
  })
}

function invalidateWorkspaceArchiveQueries(
  queryClient: QueryClient,
  workspaceSlug: string,
) {
  return Promise.all([
    queryClient.invalidateQueries({ queryKey: queryKeys.godWorkspaces, exact: true }),
    queryClient.invalidateQueries({ queryKey: queryKeys.workspaces, exact: true }),
    queryClient.invalidateQueries({ queryKey: queryKeys.workspace(workspaceSlug) }),
  ])
}

function invalidateWorkspaceArchiveQueriesOnArchived(
  queryClient: QueryClient,
  workspaceSlug: string,
  error: unknown,
) {
  if (error instanceof ApiError && error.status === 409 && error.code === "ARCHIVED") {
    return invalidateWorkspaceArchiveQueries(queryClient, workspaceSlug)
  }
}

export function useCreateWorkspace() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (input: WorkspaceCreate) => createWorkspace(input),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.godWorkspaces, exact: true }),
        queryClient.invalidateQueries({ queryKey: queryKeys.workspaces, exact: true }),
      ]),
  })
}

export function useUpdateWorkspace(workspaceSlug: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (input: WorkspaceUpdate) => updateWorkspace(workspaceSlug, input),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.godWorkspaces, exact: true }),
        queryClient.invalidateQueries({ queryKey: queryKeys.workspaces, exact: true }),
      ]),
  })
}

export function useArchiveWorkspace(workspaceSlug: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () => archiveWorkspace(workspaceSlug),
    onSuccess: () => invalidateWorkspaceArchiveQueries(queryClient, workspaceSlug),
    onError: (error) =>
      invalidateWorkspaceArchiveQueriesOnArchived(queryClient, workspaceSlug, error),
  })
}

export function useUnarchiveWorkspace(workspaceSlug: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () => unarchiveWorkspace(workspaceSlug),
    onSuccess: () => invalidateWorkspaceArchiveQueries(queryClient, workspaceSlug),
    onError: (error) =>
      invalidateWorkspaceArchiveQueriesOnArchived(queryClient, workspaceSlug, error),
  })
}
