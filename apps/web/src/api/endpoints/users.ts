import { api } from "@/api/client"
import type { components } from "@/api/schema.gen"

export type GodUser = components["schemas"]["UserRead"]
export type GodUserList = components["schemas"]["UserList"]
export type GodUserPatch =
  | { email: string }
  | { disabled: boolean }
  | { is_godmode: boolean }

export function listGodUsers(cursor: string | null): Promise<GodUserList> {
  const params = new URLSearchParams({ limit: "50" })
  if (cursor) params.set("cursor", cursor)
  return api<GodUserList>(`/users?${params.toString()}`)
}

export function patchGodUser(userId: string, input: GodUserPatch): Promise<GodUser> {
  return api<GodUser>(`/users/${encodeURIComponent(userId)}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  })
}
