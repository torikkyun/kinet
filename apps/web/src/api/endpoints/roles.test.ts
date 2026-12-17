import { afterEach, describe, expect, it, vi } from "vitest";

const apiMock = vi.hoisted(() => vi.fn());

vi.mock("@/api/client", () => ({ api: apiMock }));

import {
  cloneRole,
  createRole,
  deleteRole,
  listRoles,
  replaceRoleGrants,
  updateRole,
} from "@/api/endpoints/roles";
import type { RoleGrantInput } from "@/api/endpoints/roles";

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

describe("role mutations", () => {
  it("uses the documented endpoints and sends complete request bodies", async () => {
    apiMock.mockResolvedValue({});
    const grants: RoleGrantInput[] = [
      {
        action: "update",
        field_groups: [],
        resource: "work_item",
        scope: "assigned",
      },
    ];

    await createRole("acme team", { name: "Analyst", description: null });
    await updateRole("acme team", "role id", {
      name: "Analyst 2",
      description: "Reports",
    });
    await cloneRole("acme team", "role id", { name: "Analyst copy" });
    await replaceRoleGrants("acme team", "role id", grants);
    await deleteRole("acme team", "role id");

    expect(apiMock).toHaveBeenNthCalledWith(
      1,
      "/workspaces/acme%20team/roles",
      {
        method: "POST",
        body: JSON.stringify({ name: "Analyst", description: null }),
      },
    );
    expect(apiMock).toHaveBeenNthCalledWith(
      2,
      "/workspaces/acme%20team/roles/role%20id",
      {
        method: "PATCH",
        body: JSON.stringify({ name: "Analyst 2", description: "Reports" }),
      },
    );
    expect(apiMock).toHaveBeenNthCalledWith(
      3,
      "/workspaces/acme%20team/roles/role%20id/clone",
      {
        method: "POST",
        body: JSON.stringify({ name: "Analyst copy" }),
      },
    );
    expect(apiMock).toHaveBeenNthCalledWith(
      4,
      "/workspaces/acme%20team/roles/role%20id/grants",
      {
        method: "PUT",
        body: JSON.stringify({ grants }),
      },
    );
    expect(apiMock).toHaveBeenNthCalledWith(
      5,
      "/workspaces/acme%20team/roles/role%20id",
      { method: "DELETE" },
    );
  });
});
