import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import {
  createWorkspace,
  listWorkspaces,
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
