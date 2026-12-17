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
    resource: "work_item",
    scopes: ["all", "own", "assigned"],
  },
  {
    action: "update",
    has_field_groups: true,
    resource: "work_item",
    scopes: ["all"],
  },
  {
    action: "create",
    has_field_groups: false,
    resource: "project",
    scopes: [],
  },
];

const grants: WorkspaceRole["grants"] = [
  {
    action: "read",
    field_groups: [],
    resource: "work_item",
    scope: "assigned",
  },
  { action: "update", field_groups: [], resource: "work_item", scope: "all" },
  { action: "create", field_groups: [], resource: "project", scope: "all" },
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
    expect(
      roleList.getByRole("button", { name: /A role name long enough/ }),
    ).toBeTruthy();
    expect(
      screen.getByText("Owner", { selector: '[data-slot="card-title"]' }),
    ).toBeTruthy();
    expect(screen.getAllByText("1 member")).toHaveLength(2);
    expect(screen.getAllByText("0 overrides")).toHaveLength(2);
    expect(screen.getAllByText("Member admin")).toHaveLength(2);
    expect(screen.getByText("Assigned")).toBeTruthy();
    expect(screen.getByText("Editable field groups")).toBeTruthy();
    expect(screen.getByText("Parent work item, links")).toBeTruthy();
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(screen.queryByRole("button", { name: "Create role" })).toBeNull();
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
