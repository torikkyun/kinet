import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  catalog: [] as unknown[],
  roles: [] as unknown[],
  workspace: null as unknown,
}));

vi.mock("@/hooks/use-current-workspace", () => ({
  useCurrentWorkspace: () => ({
    workspace: mocks.workspace,
    workspaces: { isError: false, isLoading: false },
  }),
}));

vi.mock("@/features/roles/hooks/use-roles", () => ({
  usePermissionCatalog: () => ({
    data: mocks.catalog,
    error: null,
    isError: false,
    refetch: vi.fn(),
  }),
  useRoles: () => ({
    data: mocks.roles,
    error: null,
    isError: false,
    refetch: vi.fn(),
  }),
}));

vi.mock("@/components/not-found", () => ({
  NotFound: () => <h1>Page not found</h1>,
}));

import type {
  PermissionCatalogEntry,
  WorkspaceRole,
} from "@/api/endpoints/roles";
import { RolesPage } from "@/features/roles/roles-page";
import { i18n } from "@/lib/i18n";

afterEach(cleanup);

const permissions: PermissionCatalogEntry[] = [
  {
    action: "read",
    has_field_groups: false,
    resource: "workspace",
    scopes: [],
  },
  {
    action: "update",
    has_field_groups: false,
    resource: "workspace",
    scopes: [],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "role",
    scopes: [],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "member",
    scopes: [],
  },
  {
    action: "create",
    has_field_groups: false,
    resource: "member",
    scopes: [],
  },
  {
    action: "update",
    has_field_groups: false,
    resource: "member",
    scopes: [],
  },
  {
    action: "delete",
    has_field_groups: false,
    resource: "member",
    scopes: [],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "audit_log",
    scopes: [],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "project",
    scopes: [],
  },
  {
    action: "create",
    has_field_groups: false,
    resource: "project",
    scopes: [],
  },
  {
    action: "update",
    has_field_groups: false,
    resource: "project",
    scopes: [],
  },
  {
    action: "delete",
    has_field_groups: false,
    resource: "project",
    scopes: [],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "work_item",
    scopes: ["all", "own", "assigned"],
  },
  {
    action: "create",
    has_field_groups: false,
    resource: "work_item",
    scopes: [],
  },
  {
    action: "update",
    has_field_groups: true,
    resource: "work_item",
    scopes: ["all"],
  },
  {
    action: "delete",
    has_field_groups: false,
    resource: "work_item",
    scopes: ["all"],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "comment",
    scopes: ["all", "own", "assigned"],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "state",
    scopes: [],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "label",
    scopes: [],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "timeline",
    scopes: [],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "dashboard",
    scopes: [],
  },
];

const grants: WorkspaceRole["grants"] = [
  { action: "read", field_groups: [], resource: "workspace", scope: "all" },
  { action: "update", field_groups: [], resource: "workspace", scope: "all" },
  { action: "read", field_groups: [], resource: "role", scope: "all" },
  { action: "read", field_groups: [], resource: "member", scope: "all" },
  { action: "create", field_groups: [], resource: "member", scope: "all" },
  { action: "update", field_groups: [], resource: "member", scope: "all" },
  { action: "delete", field_groups: [], resource: "member", scope: "all" },
  { action: "read", field_groups: [], resource: "audit_log", scope: "all" },
  { action: "read", field_groups: [], resource: "project", scope: "all" },
  { action: "update", field_groups: [], resource: "project", scope: "all" },
  {
    action: "create",
    field_groups: [],
    resource: "project",
    scope: "all",
  },
  {
    action: "read",
    field_groups: [],
    resource: "work_item",
    scope: "assigned",
  },
  { action: "update", field_groups: [], resource: "work_item", scope: "all" },
];

function role(index: number, name: string): WorkspaceRole {
  return {
    can: { clone: false, delete: false, update: false },
    created_at: "2026-01-01T00:00:00Z",
    description: `Description for ${name}`,
    grants,
    id: `role-${index}`,
    is_member_admin: index === 0,
    name,
    override_count: index,
    updated_at: "2026-01-01T00:00:00Z",
    workspace_member_count: index + 1,
  };
}

describe("RolesPage", () => {
  beforeEach(() => {
    i18n.changeLanguage("en");
    mocks.workspace = {
      can: { read_roles: true },
      name: "Acme",
      slug: "acme",
    };
    mocks.roles = [
      role(0, "Owner"),
      role(1, "Viewer"),
      role(
        2,
        "A role name long enough to verify it stays readable on narrow screens",
      ),
      ...Array.from({ length: 9 }, (_, index) =>
        role(index + 3, `Role ${index + 4}`),
      ),
    ];
    mocks.catalog = permissions;
  });

  it("shows all roles and a read-only permission matrix", () => {
    render(<RolesPage workspaceSlug="acme" />);

    const roleList = within(
      screen.getByRole("navigation", { name: "Role list" }),
    );
    expect(roleList.getAllByRole("button")).toHaveLength(12);
    expect(roleList.queryByText(/override/)).toBeNull();
    expect(
      roleList.getByRole("button", { name: /A role name long enough/ }),
    ).toBeTruthy();
    const table = within(screen.getByRole("table"));
    expect(
      table
        .getAllByRole("rowheader")
        .map((cell) => cell.firstChild?.textContent),
    ).toEqual([
      "Workspace",
      "Role",
      "Member",
      "Audit log",
      "Project",
      "Work item",
      "Comment",
      "State",
      "Label",
      "Timeline",
      "Dashboard",
    ]);
    expect(
      screen.getByText("Owner", { selector: '[data-slot="card-title"]' }),
    ).toBeTruthy();
    expect(screen.getByText("1 person")).toBeTruthy();
    expect(screen.getByText("Assigned to 1 person")).toBeTruthy();
    expect(screen.getByText("0 overrides")).toBeTruthy();
    expect(screen.getByText("Member-admin role")).toBeTruthy();
    expect(screen.getByText("Assigned")).toBeTruthy();
    expect(
      screen.getByText("When editing a work item, all fields can be changed"),
    ).toBeTruthy();
    expect(screen.getByText("Parent work item, links")).toBeTruthy();
    expect(screen.getByText("Both levels")).toBeTruthy();
    expect(screen.getByText("Invite")).toBeTruthy();
    expect(screen.getByText("Change role")).toBeTruthy();
    expect(screen.getByText("Revoke")).toBeTruthy();
    expect(screen.getByText("Archive")).toBeTruthy();
    expect(table.getAllByText("Workspace level")).toHaveLength(2);
    expect(
      screen
        .getByRole("checkbox", {
          name: "Not granted: Project: Delete",
        })
        .getAttribute("aria-disabled"),
    ).toBe("true");
    expect(screen.queryByText("Not granted")).toBeNull();
    expect(screen.queryByRole("button", { name: "Create role" })).toBeNull();
  });

  it("describes a partial field-group grant", () => {
    mocks.roles = [
      {
        ...role(0, "Owner"),
        grants: grants.map((grant) =>
          grant.resource === "work_item" && grant.action === "update"
            ? { ...grant, field_groups: ["content", "state"] }
            : grant,
        ),
      },
    ];

    render(<RolesPage workspaceSlug="acme" />);

    expect(
      screen.getByText(
        "When editing a work item, 2/6 field groups can be changed",
      ),
    ).toBeTruthy();
  });

  it("switches the selected role and handles a long role name", () => {
    render(<RolesPage workspaceSlug="acme" />);

    fireEvent.click(screen.getByRole("button", { name: /Viewer/ }));
    expect(
      screen.getByText("Viewer", { selector: '[data-slot="card-title"]' }),
    ).toBeTruthy();

    const longName =
      "A role name long enough to verify it stays readable on narrow screens";
    fireEvent.click(screen.getByRole("button", { name: new RegExp(longName) }));
    expect(
      screen.getByText(longName, { selector: '[data-slot="card-title"]' }),
    ).toBeTruthy();
  });

  it("does not render roles for a member without role:read", () => {
    mocks.workspace = {
      can: { read_roles: false },
      name: "Acme",
      slug: "acme",
    };

    render(<RolesPage workspaceSlug="acme" />);

    expect(
      screen.getByRole("heading", { name: "Page not found" }),
    ).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Owner" })).toBeNull();
  });
});
