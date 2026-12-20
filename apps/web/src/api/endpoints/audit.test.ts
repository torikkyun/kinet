import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import {
  listInstanceAuditActors,
  listInstanceAuditLogs,
} from "@/api/endpoints/audit"

function jsonResponse(body: unknown) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "content-type": "application/json" },
  })
}

describe("instance audit endpoints", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_API_URL", "")
  })

  afterEach(() => {
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
  })

  it("uses the godmode audit endpoint and exact scope query parameters", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({ items: [], names: {}, next_cursor: null }),
    )
    vi.stubGlobal("fetch", fetchMock)

    await listInstanceAuditLogs({
      workspace: "acme",
      project: "PR01",
      instance_only: true,
    }, null)

    const url = new URL(fetchMock.mock.calls[0][0] as string, "http://localhost")
    expect(url.pathname).toBe("/api/v1/audit-logs")
    expect(Object.fromEntries(url.searchParams)).toEqual({
      limit: "50",
      workspace: "acme",
      project: "PR01",
      instance_only: "true",
    })
  })

  it("loads every page of actors while preserving the workspace filter", async () => {
    const actorId = "00000000-0000-4000-8000-000000000001"
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({
        items: [{ actor_type: "system", actor_id: null, name: "System" }],
        next_cursor: "next",
      }))
      .mockResolvedValueOnce(jsonResponse({
        items: [{ actor_type: "user", actor_id: actorId, name: "Former member" }],
        next_cursor: null,
      }))
    vi.stubGlobal("fetch", fetchMock)

    const actors = await listInstanceAuditActors("acme")

    expect(actors.map((actor) => actor.actor_type)).toEqual(["system", "user"])
    expect(fetchMock.mock.calls.map((call) => call[0] as string)).toEqual([
      "/api/v1/audit-actors?limit=200&workspace=acme",
      "/api/v1/audit-actors?limit=200&cursor=next&workspace=acme",
    ])
  })
})
