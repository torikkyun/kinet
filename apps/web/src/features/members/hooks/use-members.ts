import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import {
  inviteMember,
  listMembers,
  removeMember,
  resendMemberInvite,
  updateMember,
  type MemberInviteInput,
} from "@/api/endpoints/members"
import { queryKeys } from "@/api/query-keys"
import {
  invalidateMemberAccessQueries,
  invalidateMemberAccessQueriesOnNotFound,
} from "@/hooks/use-projects"

export function useMembers(workspaceSlug: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.workspaceMembers(workspaceSlug),
    queryFn: () => listMembers(workspaceSlug),
    refetchInterval: (query) =>
      query.state.data?.items.some((member) => member.invite?.status === "sending")
        ? 3000
        : false,
    enabled,
  })
}

export function useInviteMember(workspaceSlug: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (input: MemberInviteInput) => inviteMember(workspaceSlug, input),
    onSuccess: (member) =>
      invalidateMemberAccessQueries(queryClient, workspaceSlug, member.user_id),
  })
}

export function useUpdateMember(workspaceSlug: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ userId, roleId }: { userId: string; roleId: string | null }) =>
      updateMember(workspaceSlug, userId, { role_id: roleId }),
    onSuccess: (member) =>
      invalidateMemberAccessQueries(queryClient, workspaceSlug, member.user_id),
    onError: (error, { userId }) =>
      invalidateMemberAccessQueriesOnNotFound(queryClient, workspaceSlug, userId, error),
  })
}

export function useRemoveMember(workspaceSlug: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (userId: string) => removeMember(workspaceSlug, userId),
    onSuccess: (_data, userId) =>
      invalidateMemberAccessQueries(queryClient, workspaceSlug, userId),
    onError: (error, userId) =>
      invalidateMemberAccessQueriesOnNotFound(queryClient, workspaceSlug, userId, error),
  })
}

export function useResendMemberInvite(workspaceSlug: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (userId: string) => resendMemberInvite(workspaceSlug, userId),
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: queryKeys.workspaceMembers(workspaceSlug),
        exact: true,
      }),
  })
}
