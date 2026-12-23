import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import {
  archiveWorkspace,
  createWorkspace,
  listWorkspaces,
  unarchiveWorkspace,
  updateWorkspace,
} from "@/api/endpoints/workspaces"
import type { components } from "@/api/schema.gen"

const NOW = "2026-12-20T03:00:00Z"

function workspace(
  slug: string,
  id: string,
): components["schemas"]["WorkspaceRead"] {
  return {
    id,
    slug,
    name: slug,
    archived_at: null,
    created_at: NOW,
    updated_at: NOW,
    can: {
      archive: false,
      create_member: false,
      create_project: false,
      delete_member: false,
      manage_roles: false,
      read: true,
      read_audit: false,
      read_members: false,
      read_roles: false,
      update: false,
      update_member: false,
    },
  }
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  })
}

describe("listWorkspaces (S5)", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_API_URL", "")
  })

  afterEach(() => {
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
  })

  it("gộp mọi trang và gửi cursor của trang trước", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse({
          items: [workspace("first-workspace", "00000000-0000-4000-8000-000000000001")],
          next_cursor: "next/cursor",
        })
      )
      .mockResolvedValueOnce(
        jsonResponse({
          items: [workspace("second-workspace", "00000000-0000-4000-8000-000000000002")],
          next_cursor: null,
        })
      )
    vi.stubGlobal("fetch", fetchMock)

    const result = await listWorkspaces()

    expect(result.items.map((item) => item.slug)).toEqual([
      "first-workspace",
      "second-workspace",
    ])
    expect(result.next_cursor).toBeNull()

    const urls = fetchMock.mock.calls.map((call) => call[0] as string)
    expect(urls[0]).toBe("/api/v1/workspaces?limit=200")
    expect(urls[1]).toContain("cursor=next%2Fcursor")
  })

  it("includes archived workspaces when requested", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({ items: [], next_cursor: null }),
    )
    vi.stubGlobal("fetch", fetchMock)

    await listWorkspaces(true)

    expect(fetchMock.mock.calls[0][0]).toBe(
      "/api/v1/workspaces?limit=200&include_archived=true",
    )
  })

  it("creates a workspace with only the API's name and slug fields", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(workspace("design-team", "00000000-0000-4000-8000-000000000003"), 201),
    )
    vi.stubGlobal("fetch", fetchMock)

    await createWorkspace({ name: "Design Team", slug: "design-team" })

    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/workspaces")
    expect(fetchMock.mock.calls[0][1]).toMatchObject({
      method: "POST",
      body: JSON.stringify({ name: "Design Team", slug: "design-team" }),
    })
  })

  it("updates a workspace name without sending its immutable slug", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(workspace("design-team", "00000000-0000-4000-8000-000000000003")),
    )
    vi.stubGlobal("fetch", fetchMock)

    await updateWorkspace("design-team", { name: "Design Systems" })

    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/workspaces/design-team")
    expect(fetchMock.mock.calls[0][1]).toMatchObject({
      method: "PATCH",
      body: JSON.stringify({ name: "Design Systems" }),
    })
  })

  it("archives and unarchives a workspace with empty POST requests", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(workspace("design-team", "00000000-0000-4000-8000-000000000003")),
    )
    vi.stubGlobal("fetch", fetchMock)

    await archiveWorkspace("design team/a")
    await unarchiveWorkspace("design team/a")

    expect(fetchMock.mock.calls[0][0]).toBe(
      "/api/v1/workspaces/design%20team%2Fa/archive",
    )
    expect(fetchMock.mock.calls[0][1]).toMatchObject({ method: "POST" })
    expect(fetchMock.mock.calls[0][1]?.body).toBeUndefined()
    expect(fetchMock.mock.calls[1][0]).toBe(
      "/api/v1/workspaces/design%20team%2Fa/unarchive",
    )
    expect(fetchMock.mock.calls[1][1]).toMatchObject({ method: "POST" })
    expect(fetchMock.mock.calls[1][1]?.body).toBeUndefined()
  })
})
