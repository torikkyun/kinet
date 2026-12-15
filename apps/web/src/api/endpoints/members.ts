import { api } from "@/api/client"
import { loadAllPages } from "@/api/cursor"
import type { components } from "@/api/schema.gen"

export type WorkspaceMember = components["schemas"]["MemberRead"]
export type WorkspaceMemberList = components["schemas"]["MemberList"]
export type MemberProjectRead = components["schemas"]["MemberProjectRead"]
export type MemberInviteInput = components["schemas"]["MemberInvite"]
export type MemberUpdate = components["schemas"]["MemberUpdate"]

function membersPath(workspaceSlug: string): string {
  return `/workspaces/${encodeURIComponent(workspaceSlug)}/members`
}

function listQuery(cursor: string | null): string {
  const params = new URLSearchParams({ limit: "200" })
  if (cursor) params.set("cursor", cursor)
  return `?${params.toString()}`
}

export async function listMembers(workspaceSlug: string): Promise<WorkspaceMemberList> {
  const path = membersPath(workspaceSlug)
  const items = await loadAllPages<WorkspaceMember>((cursor) =>
    api<WorkspaceMemberList>(`${path}${listQuery(cursor)}`),
  )
  return { items, next_cursor: null }
}

export function inviteMember(
  workspaceSlug: string,
  input: MemberInviteInput,
): Promise<WorkspaceMember> {
  return api<WorkspaceMember>(membersPath(workspaceSlug), {
    method: "POST",
    body: JSON.stringify(input),
  })
}

export function updateMember(
  workspaceSlug: string,
  userId: string,
  input: MemberUpdate,
): Promise<WorkspaceMember> {
  return api<WorkspaceMember>(
    `${membersPath(workspaceSlug)}/${encodeURIComponent(userId)}`,
    {
      method: "PATCH",
      body: JSON.stringify(input),
    },
  )
}

export function removeMember(workspaceSlug: string, userId: string): Promise<void> {
  return api<void>(
    `${membersPath(workspaceSlug)}/${encodeURIComponent(userId)}`,
    { method: "DELETE" },
  )
}

export function resendMemberInvite(
  workspaceSlug: string,
  userId: string,
): Promise<WorkspaceMember> {
  return api<WorkspaceMember>(
    `${membersPath(workspaceSlug)}/${encodeURIComponent(userId)}/resend-invite`,
    { method: "POST" },
  )
}
