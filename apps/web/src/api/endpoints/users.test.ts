import { afterEach, describe, expect, it, vi } from "vitest"

import type { ApiErrorParams } from "@/api/client"
import { listGodUsers, patchGodUser } from "@/api/endpoints/users"
import type { GodUserPatch } from "@/api/endpoints/users"

const apiErrors: Array<{
  code: string
  status: number
  input: GodUserPatch
  params: ApiErrorParams
}> = [
  { code: "SELF_MODIFY_FORBIDDEN", status: 403, input: { disabled: true }, params: null },
  { code: "LAST_GODMODE", status: 409, input: { is_godmode: false }, params: null },
  { code: "EMAIL_TAKEN", status: 409, input: { email: "taken@example.test" }, params: null },
  {
    code: "VALIDATION_FAILED",
    status: 422,
    input: { email: "person@localhost" },
    params: { errors: [{ loc: ["body", "email"], type: "value_error" }] },
  },
  { code: "NOT_FOUND", status: 404, input: { disabled: true }, params: null },
]

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

describe("godmode user endpoints", () => {
  it("requests one cursor page of users", async () => {
    vi.stubEnv("VITE_API_URL", "")
    const fetchMock = vi.fn(async () =>
      new Response(JSON.stringify({ items: [], next_cursor: null }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    )
    vi.stubGlobal("fetch", fetchMock)

    await listGodUsers("cursor value")

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/users?limit=50&cursor=cursor+value",
      expect.objectContaining({ credentials: "include" }),
    )
  })

  it.each([
    ["email", { email: "new@example.test" }],
    ["disabled", { disabled: true }],
    ["is_godmode", { is_godmode: true }],
  ] as const)("sends only the %s patch field", async (_, input) => {
    vi.stubEnv("VITE_API_URL", "")
    const fetchMock = vi.fn(async () =>
      new Response(JSON.stringify({ id: "user-id" }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    )
    vi.stubGlobal("fetch", fetchMock)

    await patchGodUser("user-id", input)

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/users/user-id",
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify(input),
      }),
    )
  })

  it.each(apiErrors)("preserves the $code API error", async ({ code, status, input, params }) => {
    vi.stubEnv("VITE_API_URL", "")
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify({ error: { code, params } }), {
          status,
          headers: { "content-type": "application/json" },
        }),
      ),
    )

    await expect(patchGodUser("user-id", input)).rejects.toMatchObject({ code, status })
  })
})
