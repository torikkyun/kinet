import { afterEach, describe, expect, it, vi } from "vitest"

import {
  inviteMember,
  listMembers,
  removeMember,
  resendMemberInvite,
  updateMember,
} from "@/api/endpoints/members"

describe("member endpoints", () => {
  afterEach(() => {
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
  })

  it("loads every cursor page of workspace members", async () => {
    vi.stubEnv("VITE_API_URL", "https://api.test")
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            items: Array.from({ length: 50 }, (_, index) => ({ user_id: `user-${index}` })),
            next_cursor: "page-2",
          }),
          { status: 200, headers: { "content-type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            items: Array.from({ length: 10 }, (_, index) => ({ user_id: `user-${index + 50}` })),
            next_cursor: null,
          }),
          { status: 200, headers: { "content-type": "application/json" } },
        ),
      )
    vi.stubGlobal("fetch", fetchMock)

    const result = await listMembers("acme")

    expect(result.items).toHaveLength(60)
    expect(result.next_cursor).toBeNull()
    expect(fetchMock.mock.calls.map((call) => call[0])).toEqual([
      "https://api.test/api/v1/workspaces/acme/members?limit=200",
      "https://api.test/api/v1/workspaces/acme/members?limit=200&cursor=page-2",
    ])
  })

  it("uses the member mutation paths and keeps nullable workspace roles", async () => {
    vi.stubEnv("VITE_API_URL", "https://api.test")
    const calls: { url: string; method: string; body: string | null }[] = []
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        calls.push({
          url: input.toString(),
          method: init?.method ?? "GET",
          body: typeof init?.body === "string" ? init.body : null,
        })
        if (init?.method === "DELETE") return new Response(null, { status: 204 })
        return new Response(JSON.stringify({}), {
          status: 200,
          headers: { "content-type": "application/json" },
        })
      }),
    )

    await inviteMember("acme", {
      email: "new@example.test",
      name: "",
      locale: "vi",
      role_id: null,
      overrides: [{ project_key: "P1", role_id: "role-1" }],
    })
    await updateMember("acme", "user-1", { role_id: null })
    await removeMember("acme", "user-1")
    await resendMemberInvite("acme", "user-1")

    expect(calls).toEqual([
      {
        url: "https://api.test/api/v1/workspaces/acme/members",
        method: "POST",
        body: JSON.stringify({
          email: "new@example.test",
          name: "",
          locale: "vi",
          role_id: null,
          overrides: [{ project_key: "P1", role_id: "role-1" }],
        }),
      },
      {
        url: "https://api.test/api/v1/workspaces/acme/members/user-1",
        method: "PATCH",
        body: JSON.stringify({ role_id: null }),
      },
      {
        url: "https://api.test/api/v1/workspaces/acme/members/user-1",
        method: "DELETE",
        body: null,
      },
      {
        url: "https://api.test/api/v1/workspaces/acme/members/user-1/resend-invite",
        method: "POST",
        body: null,
      },
    ])
  })
})
