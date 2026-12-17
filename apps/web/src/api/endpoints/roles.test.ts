import { afterEach, describe, expect, it, vi } from "vitest";

const apiMock = vi.hoisted(() => vi.fn());

vi.mock("@/api/client", () => ({ api: apiMock }));

import { listRoles } from "@/api/endpoints/roles";

afterEach(() => {
  vi.clearAllMocks();
});

describe("listRoles", () => {
  it("loads every cursor page", async () => {
    apiMock
      .mockResolvedValueOnce({
        items: [{ id: "role-1", name: "Owner" }],
        next_cursor: "next",
      })
      .mockResolvedValueOnce({
        items: [{ id: "role-2", name: "Viewer" }],
        next_cursor: null,
      });

    const roles = await listRoles("acme team");

    expect(apiMock).toHaveBeenNthCalledWith(
      1,
      "/workspaces/acme%20team/roles?limit=200",
    );
    expect(apiMock).toHaveBeenNthCalledWith(
      2,
      "/workspaces/acme%20team/roles?limit=200&cursor=next",
    );
    expect(roles.map((role) => role.name)).toEqual(["Owner", "Viewer"]);
  });
});
