import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import {
  auditQuery,
  exportInstanceAuditLogs,
  exportWorkspaceAuditLogs,
  listInstanceAuditActors,
  listInstanceAuditLogs,
  listWorkspaceAuditLogs,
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

const filters = { actor_type: "user", project: "WEB", occurred_from: "2026-12-01T00:00:00Z" } as const

describe("audit endpoints", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_API_URL", "https://api.test")
  })

  afterEach(() => {
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
  })

  it("auditQuery gửi limit mặc định và cursor cho danh sách", () => {
    expect(auditQuery({}, null)).toBe("?limit=50")
    expect(auditQuery({}, "abc")).toBe("?limit=50&cursor=abc")
  })

  it("auditQuery bỏ limit và cursor khi truyền null, không để dấu ? thừa", () => {
    expect(auditQuery({}, null, null)).toBe("")
    expect(auditQuery(filters, null, null)).toBe(
      "?actor_type=user&project=WEB&occurred_from=2026-12-01T00%3A00%3A00Z",
    )
  })

  it("export workspace dùng đúng URL và bộ lọc, không có limit", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("x"))
    vi.stubGlobal("fetch", fetchMock)
    const controller = new AbortController()

    await exportWorkspaceAuditLogs("acme", filters, controller.signal)

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe(
      "https://api.test/api/v1/workspaces/acme/audit-logs.csv?actor_type=user&project=WEB&occurred_from=2026-12-01T00%3A00%3A00Z",
    )
    expect(url).not.toContain("limit")
    expect(init.signal).toBe(controller.signal)
  })

  it("export godmode dùng /audit-logs.csv và giữ workspace, instance_only", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("x"))
    vi.stubGlobal("fetch", fetchMock)

    await exportInstanceAuditLogs({ workspace: "acme", project: "WEB" }, new AbortController().signal)

    expect(fetchMock.mock.calls[0][0]).toBe(
      "https://api.test/api/v1/audit-logs.csv?workspace=acme&project=WEB",
    )
  })

  it("danh sách vẫn gửi limit=50 và URL không đổi", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [], names: {}, next_cursor: null }), {
        headers: { "content-type": "application/json" },
      }),
    )
    vi.stubGlobal("fetch", fetchMock)

    await listWorkspaceAuditLogs("acme", {}, null)
    await listInstanceAuditLogs({ instance_only: true }, "c1")

    expect(fetchMock.mock.calls[0][0]).toBe("https://api.test/api/v1/workspaces/acme/audit-logs?limit=50")
    expect(fetchMock.mock.calls[1][0]).toBe(
      "https://api.test/api/v1/audit-logs?limit=50&cursor=c1&instance_only=true",
    )
  })
})
