import type { ComponentProps } from "react"
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const mocks = vi.hoisted(() => ({
  catalog: [] as unknown[],
  roles: [] as unknown[],
  workspace: null as unknown,
  route: {
    options: null as unknown,
    status: "idle" as "idle" | "blocked",
    proceed: vi.fn(() => routerStore.resolve(true)),
    reset: vi.fn(() => routerStore.resolve(false)),
  },
  toast: {
    success: vi.fn(),
  },
  mutations: {
    create: {
      mutateAsync: vi.fn(),
      isPending: false,
      error: null as unknown,
      reset: vi.fn(),
    },
    update: {
      mutateAsync: vi.fn(),
      isPending: false,
      error: null as unknown,
      reset: vi.fn(),
    },
    clone: {
      mutateAsync: vi.fn(),
      isPending: false,
      error: null as unknown,
      reset: vi.fn(),
    },
    remove: {
      mutateAsync: vi.fn(),
      isPending: false,
      error: null as unknown,
      reset: vi.fn(),
    },
    grants: {
      mutateAsync: vi.fn(),
      isPending: false,
      error: null as unknown,
      reset: vi.fn(),
    },
  },
}))

// A tiny router: navigate asks the blocker first and keeps a blocked change until proceed or reset.
const routerStore = vi.hoisted(() => {
  const listeners = new Set<() => void>()
  const store = {
    search: {} as Record<string, unknown>,
    pending: null as null | (() => void),
    subscribe(listener: () => void) {
      listeners.add(listener)
      return () => {
        listeners.delete(listener)
      }
    },
    notify() {
      for (const listener of listeners) listener()
    },
    navigate(options: {
      search?: (previous: Record<string, unknown>) => Record<string, unknown>
      ignoreBlocker?: boolean
    }) {
      const nextSearch = options.search ? options.search(store.search) : store.search
      const apply = () => {
        store.search = nextSearch
        store.notify()
      }
      const shouldBlockFn = (mocks.route.options as {
        shouldBlockFn?: (args: unknown) => boolean
      } | null)?.shouldBlockFn
      const blocked = shouldBlockFn?.({
        current: { pathname: "/w/acme/roles", search: store.search },
        next: { pathname: "/w/acme/roles", search: nextSearch },
      })
      if (blocked && !options.ignoreBlocker) {
        store.pending = apply
        mocks.route.status = "blocked"
        store.notify()
        return
      }
      apply()
    },
    resolve(proceed: boolean) {
      const pending = store.pending
      store.pending = null
      mocks.route.status = "idle"
      if (proceed) pending?.()
      store.notify()
    },
  }
  return store
})

vi.mock("@tanstack/react-router", async () => {
  const { useSyncExternalStore } = await import("react")
  return {
  Link: (
    props: ComponentProps<"a"> & {
      params?: { workspaceSlug: string }
      to: string
    },
  ) => {
    const { children, params, to, ...linkProps } = props
    return (
      <a
        href={to.replace("$workspaceSlug", params?.workspaceSlug ?? "")}
        {...linkProps}
      >
        {children}
      </a>
    )
  },
  useSearch: () => useSyncExternalStore(routerStore.subscribe, () => routerStore.search),
  useNavigate: () => routerStore.navigate,
  useBlocker: (options: unknown) => {
    mocks.route.options = options
    const status = useSyncExternalStore(routerStore.subscribe, () => mocks.route.status)
    return { status, proceed: mocks.route.proceed, reset: mocks.route.reset }
  },
  }
})

vi.mock("sonner", () => ({ toast: mocks.toast }))

vi.mock("@/hooks/use-current-workspace", () => ({
  useCurrentWorkspace: () => ({
    workspace: mocks.workspace,
    workspaces: { isError: false, isLoading: false },
  }),
}))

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
  useCreateRole: () => mocks.mutations.create,
  useUpdateRole: () => mocks.mutations.update,
  useCloneRole: () => mocks.mutations.clone,
  useDeleteRole: () => mocks.mutations.remove,
  useReplaceRoleGrants: () => mocks.mutations.grants,
}))

vi.mock("@/components/not-found", () => ({
  NotFound: () => <h1>Page not found</h1>,
}))

import type {
  PermissionCatalogEntry,
  WorkspaceRole,
} from "@/api/endpoints/roles"
import { ApiError } from "@/api/client"
import { RolesPage } from "@/features/roles/roles-page"
import { i18n } from "@/lib/i18n"

afterEach(cleanup)

const permissions: PermissionCatalogEntry[] = [
  {
    action: "read",
    has_field_groups: false,
    resource: "workspace",
    scopes: ["all"],
  },
  {
    action: "update",
    has_field_groups: false,
    resource: "workspace",
    scopes: ["all"],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "role",
    scopes: ["all"],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "member",
    scopes: ["all"],
  },
  {
    action: "create",
    has_field_groups: false,
    resource: "member",
    scopes: ["all"],
  },
  {
    action: "update",
    has_field_groups: false,
    resource: "member",
    scopes: ["all"],
  },
  {
    action: "delete",
    has_field_groups: false,
    resource: "member",
    scopes: ["all"],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "audit_log",
    scopes: ["all"],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "project",
    scopes: ["all"],
  },
  {
    action: "create",
    has_field_groups: false,
    resource: "project",
    scopes: ["all"],
  },
  {
    action: "update",
    has_field_groups: false,
    resource: "project",
    scopes: ["all"],
  },
  {
    action: "delete",
    has_field_groups: false,
    resource: "project",
    scopes: ["all"],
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
    scopes: ["all"],
  },
  {
    action: "update",
    has_field_groups: true,
    resource: "work_item",
    scopes: ["all", "own", "assigned"],
  },
  {
    action: "delete",
    has_field_groups: false,
    resource: "work_item",
    scopes: ["all", "own", "assigned"],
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
    scopes: ["all"],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "label",
    scopes: ["all"],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "timeline",
    scopes: ["all"],
  },
  {
    action: "read",
    has_field_groups: false,
    resource: "dashboard",
    scopes: ["all"],
  },
]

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
]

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
  }
}

describe("RolesPage", () => {
  beforeEach(() => {
    mocks.route.options = null
    mocks.route.status = "idle"
    mocks.route.proceed.mockClear()
    mocks.route.reset.mockClear()
    routerStore.search = {}
    routerStore.pending = null
    mocks.toast.success.mockReset()
    for (const mutation of Object.values(mocks.mutations)) {
      mutation.mutateAsync.mockReset()
      mutation.mutateAsync.mockResolvedValue({})
      mutation.reset.mockReset()
      mutation.error = null
      mutation.isPending = false
    }
    i18n.changeLanguage("en")
    mocks.workspace = {
      can: { read_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      role(0, "Owner"),
      role(1, "Viewer"),
      role(
        2,
        "Project-specific permission role for mobile viewport overflow checks and labels.",
      ),
      ...Array.from({ length: 9 }, (_, index) =>
        role(index + 3, `Role ${index + 4}`),
      ),
    ]
    mocks.catalog = permissions
  })

  it("shows all roles and a read-only permission matrix", () => {
    render(<RolesPage workspaceSlug="acme" />)

    const roleList = within(
      screen.getByRole("navigation", { name: "Role list" }),
    )
    expect(roleList.getAllByRole("button")).toHaveLength(12)
    expect(roleList.queryByText(/override/)).toBeNull()
    expect(
      roleList.getByRole("button", {
        name: /Project-specific permission role for mobile viewport overflow checks and labels/,
      }),
    ).toBeTruthy()
    const table = within(screen.getByRole("table"))
    const notApplicableMark = table.getAllByText("—")[0]!
    expect(notApplicableMark.getAttribute("aria-hidden")).toBe("true")
    expect(table.getAllByText("Not applicable").length).toBeGreaterThan(0)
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
    ])
    expect(
      screen.getByText("Owner", { selector: '[data-slot="card-title"]' }),
    ).toBeTruthy()
    expect(screen.getByText("1 person")).toBeTruthy()
    expect(screen.queryByText(/Assigned to/)).toBeNull()
    expect(screen.queryByText(/Project-specific assignments/)).toBeNull()
    expect(screen.getByText("Member-admin role")).toBeTruthy()
    expect(screen.getByText("Assigned")).toBeTruthy()
    expect(
      screen.getByText("When editing a work item, all fields can be changed"),
    ).toBeTruthy()
    expect(screen.getByText("Parent work item, links")).toBeTruthy()
    expect(table.getByText("Both levels")).toBeTruthy()
    expect(screen.getByText("Invite")).toBeTruthy()
    expect(screen.getByText("Change role")).toBeTruthy()
    expect(screen.getByText("Revoke")).toBeTruthy()
    expect(screen.getByText("Archive")).toBeTruthy()
    expect(table.getAllByText("Workspace level")).toHaveLength(2)
    const workspaceRow = screen
      .getByRole("rowheader", { name: "Workspace" })
      .closest("tr")!
    expect(
      within(workspaceRow).queryByText("All", {
        selector: '[data-slot="badge"]',
      }),
    ).toBeNull()
    expect(
      screen
        .getByRole("checkbox", {
          name: "Not granted: Project: Delete",
        })
        .getAttribute("aria-disabled"),
    ).toBe("true")
    expect(screen.queryByText("Not granted")).toBeNull()
    expect(screen.queryByRole("button", { name: "Create role" })).toBeNull()
  })

  it("keeps the mobile resource label visible and marks changed resources", () => {
    mocks.workspace = {
      can: { manage_roles: true, read_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
      },
    ]

    render(<RolesPage workspaceSlug="acme" />)

    const commentTrigger = screen.getByRole("button", { name: /Comment/ })
    const collapsible = commentTrigger.parentElement!
    fireEvent.click(commentTrigger)
    fireEvent.click(
      within(collapsible).getByRole("checkbox", {
        name: "Comment: Read",
      }),
    )

    const updatedTrigger = within(collapsible).getByRole("button", {
      name: /Comment/,
    })
    expect(updatedTrigger.textContent).toContain("Read")
    expect(updatedTrigger.textContent).not.toContain("Read (All)")
    expect(updatedTrigger.textContent).toContain("Unsaved")
    expect(
      screen.getByRole("button", { name: /Work item/ }).textContent,
    ).toContain("Read (Assigned)")
  })

  it("shows a sticky change list and counts workspace plus project assignments", () => {
    mocks.workspace = {
      can: { manage_roles: true, read_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
        override_count: 3,
        workspace_member_count: 2,
      },
    ]

    render(<RolesPage workspaceSlug="acme" />)

    const commentTrigger = screen.getByRole("button", { name: /Comment/ })
    fireEvent.click(commentTrigger)
    const collapsible = commentTrigger.parentElement!
    fireEvent.click(
      within(collapsible).getByRole("checkbox", {
        name: "Comment: Read",
      }),
    )

    const changeBar = screen.getByRole("region", { name: "Unsaved changes" })
    expect(within(changeBar).getByRole("status").textContent).toBe(
      "1 unsaved change",
    )
    expect(changeBar.textContent).toContain(
      "Saving applies immediately to 5 people.",
    )

    fireEvent.click(
      within(changeBar).getByRole("button", { name: "View changes" }),
    )
    const changeList = within(changeBar).getByRole("list", {
      name: "Permission changes",
    })
    expect(changeList.textContent).toContain("Added")
    expect(changeList.textContent).toContain("Comment: Read")
  })

  it("marks added, removed, and edited permission cells accessibly", () => {
    mocks.workspace = {
      can: { manage_roles: true, read_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
      },
    ]

    render(<RolesPage workspaceSlug="acme" />)

    const commentTrigger = screen.getByRole("button", { name: /Comment/ })
    const commentMatrix = commentTrigger.parentElement!
    fireEvent.click(commentTrigger)
    fireEvent.click(
      within(commentMatrix).getByRole("checkbox", {
        name: "Comment: Read",
      }),
    )
    expect(
      within(commentMatrix).getByText("Added, Unsaved", {
        selector: "span.sr-only",
      }),
    ).toBeTruthy()

    const workspaceTrigger = screen.getByRole("button", { name: /Workspace/ })
    const workspaceMatrix = workspaceTrigger.parentElement!
    fireEvent.click(workspaceTrigger)
    fireEvent.click(
      within(workspaceMatrix).getByRole("checkbox", {
        name: "Workspace: Read",
      }),
    )
    expect(
      within(workspaceMatrix).getByText("Removed, Unsaved", {
        selector: "span.sr-only",
      }),
    ).toBeTruthy()

    const workItemTrigger = screen.getByRole("button", { name: /Work item/ })
    const workItemMatrix = workItemTrigger.parentElement!
    fireEvent.click(workItemTrigger)
    fireEvent.click(
      within(workItemMatrix).getByRole("combobox", {
        name: "Scope for Work item: Read",
      }),
    )
    const ownOption = screen.getByRole("option", { name: "Own" })
    fireEvent.pointerDown(ownOption, { pointerType: "mouse" })
    fireEvent.click(ownOption)
    expect(
      within(workItemMatrix).getByText("Changed, Unsaved", {
        selector: "span.sr-only",
      }),
    ).toBeTruthy()
  })

  it("warns when draft grants make the role a member-admin role", () => {
    mocks.workspace = {
      can: { manage_roles: true, read_roles: true },
      name: "Acme",
      slug: "acme",
    }
    const nonAdminGrants = grants.filter(
      (grant) => grant.resource !== "member" || grant.action === "read",
    )
    mocks.roles = [
      {
        ...role(1, "Analyst"),
        can: { clone: false, delete: false, update: true },
        grants: nonAdminGrants,
        is_member_admin: false,
      },
    ]

    render(<RolesPage workspaceSlug="acme" />)

    expect(
      screen.queryByText("This role will become a member-admin role"),
    ).toBeNull()
    const memberTrigger = screen.getByRole("button", { name: /^Member/ })
    const memberMatrix = memberTrigger.parentElement!
    fireEvent.click(memberTrigger)
    fireEvent.click(
      within(memberMatrix).getByRole("checkbox", {
        name: "Member: Create",
      }),
    )

    expect(
      screen.getByText("This role will become a member-admin role"),
    ).toBeTruthy()
  })

  it("warns when draft grants stop making the role a member-admin role", () => {
    mocks.workspace = {
      can: { manage_roles: true, read_roles: true },
      name: "Acme",
      slug: "acme",
    }
    const onlyMemberReadAndCreate = grants.filter(
      (grant) =>
        grant.resource !== "member" ||
        grant.action === "read" ||
        grant.action === "create",
    )
    mocks.roles = [
      {
        ...role(0, "Administrator"),
        can: { clone: false, delete: false, update: true },
        grants: onlyMemberReadAndCreate,
        is_member_admin: true,
      },
    ]

    render(<RolesPage workspaceSlug="acme" />)

    const memberTrigger = screen.getByRole("button", { name: /^Member/ })
    const memberMatrix = memberTrigger.parentElement!
    fireEvent.click(memberTrigger)
    fireEvent.click(
      within(memberMatrix).getByRole("checkbox", {
        name: "Member: Create",
      }),
    )

    expect(
      screen.getByText("This role will no longer be a member-admin role"),
    ).toBeTruthy()
  })

  it("warns about ineffective comment access and offers to grant work item read", () => {
    mocks.workspace = {
      can: { manage_roles: true, read_roles: true },
      name: "Acme",
      slug: "acme",
    }
    const commentOnlyGrants = grants.filter(
      (grant) => grant.resource !== "work_item" || grant.action !== "read",
    )
    mocks.roles = [
      {
        ...role(1, "Comment role"),
        can: { clone: false, delete: false, update: true },
        grants: [
          ...commentOnlyGrants,
          {
            action: "read",
            field_groups: [],
            resource: "comment",
            scope: "all",
          },
        ],
        is_member_admin: false,
      },
    ]

    render(<RolesPage workspaceSlug="acme" />)

    expect(screen.getByText("Comment permissions have no effect")).toBeTruthy()
    fireEvent.click(screen.getByRole("button", { name: "Grant Read" }))

    expect(screen.queryByText("Comment permissions have no effect")).toBeNull()
  })

  it("shows success toasts for saving and role mutations", async () => {
    mocks.workspace = {
      can: { manage_roles: true, read_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
      },
    ]
    render(<RolesPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("button", { name: "Create role" }))
    let dialog = screen.getByRole("dialog")
    fireEvent.change(within(dialog).getByRole("textbox", { name: "Role name" }), {
      target: { value: "New role" },
    })
    fireEvent.click(
      within(dialog).getByRole("button", { name: "Create role" }),
    )
    await vi.waitFor(() =>
      expect(mocks.toast.success).toHaveBeenLastCalledWith(
        "New role was created.",
      ),
    )

    fireEvent.click(screen.getByRole("button", { name: "Rename" }))
    dialog = screen.getByRole("dialog")
    fireEvent.change(within(dialog).getByRole("textbox", { name: "Role name" }), {
      target: { value: "Renamed role" },
    })
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }))
    await vi.waitFor(() =>
      expect(mocks.toast.success).toHaveBeenLastCalledWith(
        "Renamed role was renamed.",
      ),
    )

    fireEvent.click(screen.getByRole("button", { name: "Clone" }))
    dialog = screen.getByRole("dialog")
    fireEvent.click(within(dialog).getByRole("button", { name: "Clone" }))
    await vi.waitFor(() =>
      expect(mocks.toast.success).toHaveBeenLastCalledWith(
        "Owner (copy) was cloned.",
      ),
    )

    fireEvent.click(screen.getByRole("checkbox", { name: "Workspace: Read" }))
    fireEvent.click(screen.getByRole("button", { name: "Save" }))
    await vi.waitFor(() =>
      expect(mocks.toast.success).toHaveBeenLastCalledWith(
        "Permissions for Owner were saved.",
      ),
    )

    fireEvent.click(screen.getByRole("button", { name: "Delete" }))
    const alertDialog = screen.getByRole("alertdialog")
    fireEvent.click(within(alertDialog).getByRole("button", { name: "Delete" }))
    await vi.waitFor(() =>
      expect(mocks.toast.success).toHaveBeenLastCalledWith(
        "Owner was deleted.",
      ),
    )
    expect(mocks.toast.success).toHaveBeenCalledTimes(5)
  }, 15_000)

  it("shows the project-specific assignment count only for a role that has overrides", () => {
    mocks.roles = [
      {
        ...role(0, "Guest"),
        override_count: 3,
        workspace_member_count: 0,
      },
    ]

    render(<RolesPage workspaceSlug="acme" />)

    expect(screen.getByText("Project-specific assignments: 3")).toBeTruthy()
    expect(screen.queryByText("Not assigned to anyone")).toBeNull()
  })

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
    ]

    render(<RolesPage workspaceSlug="acme" />)

    expect(
      screen.getByText(
        "When editing a work item, 2/6 field groups can be changed",
      ),
    ).toBeTruthy()
  })

  it("switches the selected role and handles a long role name", () => {
    render(<RolesPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("button", { name: /Viewer/ }))
    expect(
      screen.getByText("Viewer", { selector: '[data-slot="card-title"]' }),
    ).toBeTruthy()

    const longName =
      "Project-specific permission role for mobile viewport overflow checks and labels."
    fireEvent.click(screen.getByRole("button", { name: new RegExp(longName) }))
    expect(
      screen.getByText(longName, { selector: '[data-slot="card-title"]' }),
    ).toBeTruthy()
  })

  it("does not render roles for a member without role:read", () => {
    mocks.workspace = {
      can: { read_roles: false },
      name: "Acme",
      slug: "acme",
    }

    render(<RolesPage workspaceSlug="acme" />)

    expect(screen.getByRole("heading", { name: "Page not found" })).toBeTruthy()
    expect(screen.queryByRole("heading", { name: "Owner" })).toBeNull()
  })

  it("enables matrix editing only for a role and workspace that allow it", () => {
    mocks.workspace = {
      can: { read_roles: true, manage_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
      },
    ]

    render(<RolesPage workspaceSlug="acme" />)

    expect(screen.getByRole("button", { name: "Create role" })).toBeTruthy()
    expect(screen.getByRole("button", { name: "Rename" })).toBeTruthy()
    expect(screen.getByRole("button", { name: "Clone" })).toBeTruthy()
    expect(screen.getByRole("button", { name: "Delete" })).toBeTruthy()
    expect(
      screen
        .getByRole("checkbox", { name: "Workspace: Read" })
        .hasAttribute("disabled"),
    ).toBe(false)
    expect(
      screen.queryByRole("combobox", { name: "Scope for Workspace: Read" }),
    ).toBeNull()
    expect(
      screen.getByRole("combobox", { name: "Scope for Work item: Read" }),
    ).toBeTruthy()
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull()
    fireEvent.click(screen.getByRole("checkbox", { name: "Workspace: Read" }))
    expect(
      screen.getByRole("button", { name: "Save" }).hasAttribute("disabled"),
    ).toBe(false)
  })

  it("asks before switching roles with unsaved changes and keeps the matrix if canceled", () => {
    mocks.workspace = {
      can: { read_roles: true, manage_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
      },
      role(1, "Viewer"),
    ]
    render(<RolesPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("checkbox", { name: "Workspace: Read" }))
    fireEvent.click(screen.getByRole("button", { name: /Viewer/ }))

    expect(screen.getByRole("alertdialog")).toBeTruthy()
    expect(screen.getByText("Discard unsaved changes?")).toBeTruthy()
    fireEvent.click(screen.getByRole("button", { name: "Stay" }))

    expect(
      screen.getByText("Owner", { selector: '[data-slot="card-title"]' }),
    ).toBeTruthy()
    expect(
      screen
        .getByRole("checkbox", { name: "Workspace: Read" })
        .getAttribute("aria-checked"),
    ).toBe("false")
  })

  it("blocks saving when all field groups are cleared and sends full grants after restoring them", async () => {
    mocks.workspace = {
      can: { read_roles: true, manage_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
      },
    ]
    mocks.mutations.grants.mutateAsync.mockResolvedValue({})
    render(<RolesPage workspaceSlug="acme" />)

    for (const label of [
      "Content",
      "State",
      "Schedule",
      "Assignment",
      "Classification",
      "Structure",
    ]) {
      fireEvent.click(screen.getByRole("checkbox", { name: label }))
    }
    expect(
      screen.getByText("Select at least one field group to continue."),
    ).toBeTruthy()
    expect(
      screen.getByRole("button", { name: "Save" }).hasAttribute("disabled"),
    ).toBe(true)

    fireEvent.click(screen.getByRole("checkbox", { name: "Content" }))
    for (const label of [
      "State",
      "Schedule",
      "Assignment",
      "Classification",
      "Structure",
    ]) {
      fireEvent.click(screen.getByRole("checkbox", { name: label }))
    }
    fireEvent.click(
      screen.getByRole("combobox", { name: "Scope for Work item: Read" }),
    )
    const ownOption = screen.getByRole("option", { name: "Own" })
    fireEvent.pointerDown(ownOption, { pointerType: "mouse" })
    fireEvent.click(ownOption)
    await vi.waitFor(() => {
      expect(
        screen
          .getByRole("combobox", { name: "Scope for Work item: Read" })
          .textContent?.trim(),
      ).toContain("Own")
      expect(
        screen.getByRole("button", { name: "Save" }).hasAttribute("disabled"),
      ).toBe(false)
    })
    fireEvent.click(screen.getByRole("button", { name: "Save" }))
    await vi.waitFor(() =>
      expect(mocks.mutations.grants.mutateAsync).toHaveBeenCalled(),
    )
    const request = mocks.mutations.grants.mutateAsync.mock.calls[0]?.[0] as {
      grants: Array<{
        action: string
        field_groups: string[]
        resource: string
        scope: string
      }>
    }
    expect(request.grants).toHaveLength(grants.length)
    expect(
      request.grants.find(
        (grant) => grant.resource === "work_item" && grant.action === "update",
      )?.field_groups,
    ).toEqual([])
    expect(
      request.grants.find(
        (grant) => grant.resource === "work_item" && grant.action === "read",
      )?.scope,
    ).toBe("own")
  }, 15_000)

  it("does not send duplicate grant requests while the first save is pending", async () => {
    mocks.workspace = {
      can: { read_roles: true, manage_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
      },
    ]
    let resolveMutation: (value: unknown) => void = () => {}
    mocks.mutations.grants.mutateAsync.mockReturnValue(
      new Promise((resolve) => {
        resolveMutation = resolve
      }),
    )
    render(<RolesPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("checkbox", { name: "Workspace: Read" }))
    const saveButton = screen.getByRole("button", { name: "Save" })
    fireEvent.click(saveButton)
    fireEvent.click(saveButton)

    expect(mocks.mutations.grants.mutateAsync).toHaveBeenCalledTimes(1)
    resolveMutation({})
    await vi.waitFor(() =>
      expect(
        screen.queryByRole("region", { name: "Unsaved changes" }),
      ).toBeNull(),
    )
  })

  it("does not send duplicate delete requests while the first delete is pending", async () => {
    mocks.workspace = {
      can: { read_roles: true, manage_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
      },
    ]
    let resolveMutation: (value: unknown) => void = () => {}
    mocks.mutations.remove.mutateAsync.mockReturnValue(
      new Promise((resolve) => {
        resolveMutation = resolve
      }),
    )
    render(<RolesPage workspaceSlug="acme" />)

    fireEvent.click(screen.getAllByRole("button", { name: "Delete" })[0]!)
    const deleteButton = within(screen.getByRole("alertdialog")).getByRole(
      "button",
      { name: "Delete" },
    )
    fireEvent.click(deleteButton)
    fireEvent.click(deleteButton)

    expect(mocks.mutations.remove.mutateAsync).toHaveBeenCalledTimes(1)
    resolveMutation({})
    await vi.waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull())
  })

  it("uses the router blocker for external navigation and tab-close prompts", () => {
    mocks.workspace = {
      can: { read_roles: true, manage_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
      },
    ]
    const view = render(<RolesPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("checkbox", { name: "Workspace: Read" }))
    const options = mocks.route.options as {
      enableBeforeUnload: boolean
      shouldBlockFn: (args: {
        current: { pathname: string; search: Record<string, unknown> }
        next: { pathname: string; search: Record<string, unknown> }
      }) => boolean
    }
    expect(options.enableBeforeUnload).toBe(true)
    expect(
      options.shouldBlockFn({
        current: { pathname: "/w/acme/roles", search: {} },
        next: { pathname: "/w/acme/members", search: {} },
      }),
    ).toBe(true)

    expect(
      options.shouldBlockFn({
        current: { pathname: "/w/acme/roles", search: { role: "role-0" } },
        next: { pathname: "/w/acme/roles", search: { role: "role-1" } },
      }),
    ).toBe(true)

    mocks.route.status = "blocked"
    view.rerender(<RolesPage workspaceSlug="acme" />)
    fireEvent.click(screen.getByRole("button", { name: "Discard changes" }))
    expect(mocks.route.proceed).toHaveBeenCalled()
  })

  it("keeps the form open and marks the name on ROLE_NAME_TAKEN", async () => {
    mocks.workspace = {
      can: { read_roles: true, manage_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
      },
    ]
    mocks.mutations.create.mutateAsync.mockRejectedValue(
      new ApiError(409, "ROLE_NAME_TAKEN"),
    )
    const view = render(<RolesPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("button", { name: "Create role" }))
    const name = screen.getByRole("textbox", { name: "Role name" })
    fireEvent.change(name, { target: { value: "Owner" } })
    fireEvent.click(screen.getByRole("button", { name: "Create role" }))
    await vi.waitFor(() =>
      expect(mocks.mutations.create.mutateAsync).toHaveBeenCalled(),
    )
    mocks.mutations.create.error = new ApiError(409, "ROLE_NAME_TAKEN")
    view.rerender(<RolesPage workspaceSlug="acme" />)

    expect(screen.getByRole("dialog")).toBeTruthy()
    expect(
      (screen.getByRole("textbox", { name: "Role name" }) as HTMLInputElement)
        .value,
    ).toBe("Owner")
    const taken = screen.getByText("That role name is already used in this workspace.")
    expect(
      screen.getByRole("textbox", { name: "Role name" }).getAttribute("aria-describedby"),
    ).toBe("role-name-taken-error")
    expect(document.getElementById("role-name-taken-error")).toBe(taken)
  })

  it("shows ROLE_IN_USE in the delete dialog without closing it", async () => {
    mocks.workspace = {
      can: { read_roles: true, manage_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
      },
    ]
    mocks.mutations.remove.mutateAsync.mockRejectedValue(
      new ApiError(409, "ROLE_IN_USE"),
    )
    const view = render(<RolesPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("button", { name: "Delete" }))
    fireEvent.click(screen.getByRole("button", { name: "Delete" }))
    await vi.waitFor(() =>
      expect(mocks.mutations.remove.mutateAsync).toHaveBeenCalledWith("role-0"),
    )
    mocks.mutations.remove.error = new ApiError(409, "ROLE_IN_USE")
    view.rerender(<RolesPage workspaceSlug="acme" />)

    expect(screen.getByRole("alertdialog")).toBeTruthy()
    expect(screen.getByText("Could not delete Owner")).toBeTruthy()
    expect(
      screen.getByText(
        "Workspace assignments: 1; project-specific assignments: 0. Reassign these people before deleting the role.",
      ),
    ).toBeTruthy()
    expect(
      within(screen.getByRole("alertdialog")).getByRole("link", {
        name: "View these people",
      }).getAttribute("href"),
    ).toBe("/w/acme/members")
  })

  it("shows translated grant validation errors without technical paths", async () => {
    mocks.workspace = {
      can: { read_roles: true, manage_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
      },
    ]
    mocks.mutations.grants.mutateAsync.mockRejectedValue(
      new ApiError(422, "VALIDATION_FAILED", {
        errors: [{ loc: ["body", "grants", 0, "field_groups"] }],
      }),
    )
    const view = render(<RolesPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("checkbox", { name: "Workspace: Read" }))
    fireEvent.click(screen.getByRole("button", { name: "Save" }))
    await vi.waitFor(() =>
      expect(mocks.mutations.grants.mutateAsync).toHaveBeenCalled(),
    )
    mocks.mutations.grants.error = new ApiError(422, "VALIDATION_FAILED", {
      errors: [{ loc: ["body", "grants", 0, "field_groups"] }],
    })
    view.rerender(<RolesPage workspaceSlug="acme" />)

    expect(
      screen
        .getByRole("checkbox", { name: "Workspace: Read" })
        .getAttribute("aria-checked"),
    ).toBe("false")
    expect(screen.getByText("Check the selected field groups.")).toBeTruthy()
    expect(screen.queryByText(/grants\.0\.field_groups/)).toBeNull()

    mocks.mutations.grants.error = new ApiError(422, "GRANT_INVALID")
    view.rerender(<RolesPage workspaceSlug="acme" />)
    expect(
      screen.getByText("The grant is not valid for the permission catalog."),
    ).toBeTruthy()
    expect(screen.queryByText(/grants\.0\.field_groups/)).toBeNull()
  })

  it("keeps the form open with entered values after ARCHIVED", async () => {
    mocks.workspace = {
      can: { read_roles: true, manage_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
      },
    ]
    mocks.mutations.create.mutateAsync.mockRejectedValue(
      new ApiError(409, "ARCHIVED"),
    )
    const view = render(<RolesPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("button", { name: "Create role" }))
    fireEvent.change(screen.getByRole("textbox", { name: "Role name" }), {
      target: { value: "Analyst" },
    })
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Create role",
      }),
    )
    await vi.waitFor(() =>
      expect(mocks.mutations.create.mutateAsync).toHaveBeenCalled(),
    )
    mocks.mutations.create.error = new ApiError(409, "ARCHIVED")
    view.rerender(<RolesPage workspaceSlug="acme" />)

    expect(screen.getByRole("dialog")).toBeTruthy()
    expect(
      (screen.getByRole("textbox", { name: "Role name" }) as HTMLInputElement)
        .value,
    ).toBe("Analyst")
    expect(
      screen.getByText(
        "This workspace or project is archived and cannot be changed.",
      ),
    ).toBeTruthy()
  })

  it("maps VALIDATION_FAILED field locations to the role name", async () => {
    mocks.workspace = {
      can: { read_roles: true, manage_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
      },
    ]
    mocks.mutations.create.mutateAsync.mockRejectedValue(
      new ApiError(422, "VALIDATION_FAILED", {
        errors: [{ loc: ["body", "name"], type: "value_error" }],
      }),
    )
    const view = render(<RolesPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("button", { name: "Create role" }))
    fireEvent.change(screen.getByRole("textbox", { name: "Role name" }), {
      target: { value: "Analyst" },
    })
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Create role",
      }),
    )
    await vi.waitFor(() =>
      expect(mocks.mutations.create.mutateAsync).toHaveBeenCalled(),
    )
    mocks.mutations.create.error = new ApiError(422, "VALIDATION_FAILED", {
      errors: [{ loc: ["body", "name"], type: "value_error" }],
    })
    view.rerender(<RolesPage workspaceSlug="acme" />)

    expect(
      screen
        .getByRole("textbox", { name: "Role name" })
        .getAttribute("aria-invalid"),
    ).toBe("true")
    expect(
      screen
        .getByRole("textbox", { name: "Role name" })
        .getAttribute("aria-describedby"),
    ).toBe("role-name-validation-error")
    expect(
      screen.getByText("The submitted data is invalid. Check the fields."),
    ).toBeTruthy()
    expect(document.getElementById("role-name-validation-error")?.textContent).toBe(
      "The submitted data is invalid. Check the fields.",
    )
  })

  it("reports NOT_FOUND after a role target disappears", async () => {
    mocks.workspace = {
      can: { read_roles: true, manage_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
      },
    ]
    mocks.mutations.create.mutateAsync.mockRejectedValue(
      new ApiError(404, "NOT_FOUND"),
    )
    const view = render(<RolesPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("button", { name: "Create role" }))
    fireEvent.change(screen.getByRole("textbox", { name: "Role name" }), {
      target: { value: "Analyst" },
    })
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Create role",
      }),
    )
    await vi.waitFor(() =>
      expect(mocks.mutations.create.mutateAsync).toHaveBeenCalled(),
    )
    view.rerender(<RolesPage workspaceSlug="acme" />)

    expect(screen.queryByRole("dialog")).toBeNull()
    expect(screen.getByText("Resource not found.")).toBeTruthy()
  })

  it("does not submit a second time while the API is slow", async () => {
    mocks.workspace = {
      can: { read_roles: true, manage_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      {
        ...role(0, "Owner"),
        can: { clone: true, delete: true, update: true },
      },
    ]
    let resolveMutation: (value: WorkspaceRole) => void = () => {}
    mocks.mutations.create.mutateAsync.mockReturnValue(
      new Promise<WorkspaceRole>((resolve) => {
        resolveMutation = resolve
      }),
    )
    render(<RolesPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("button", { name: "Create role" }))
    const dialog = screen.getByRole("dialog")
    fireEvent.change(
      within(dialog).getByRole("textbox", { name: "Role name" }),
      {
        target: { value: "Analyst" },
      },
    )
    const form = dialog.querySelector("form")
    if (!form) throw new Error("Role form was not rendered")
    fireEvent.submit(form)
    fireEvent.submit(form)

    expect(mocks.mutations.create.mutateAsync).toHaveBeenCalledTimes(1)
    resolveMutation(role(20, "Analyst"))
    await vi.waitFor(() => expect(screen.queryByRole("dialog")).toBeNull())
  })
})

describe("RolesPage role in the URL (U7)", () => {
  beforeEach(() => {
    i18n.changeLanguage("en")
    mocks.route.options = null
    routerStore.search = {}
    mocks.catalog = permissions
    mocks.workspace = {
      can: { read_roles: true, manage_roles: true },
      name: "Acme",
      slug: "acme",
    }
    mocks.roles = [
      { ...role(0, "Owner"), can: { clone: true, delete: true, update: true } },
      role(1, "Viewer"),
    ]
  })

  it("reports NOT_FOUND from a dirty save without asking to discard changes", async () => {
    mocks.mutations.grants.mutateAsync.mockRejectedValueOnce(new ApiError(404, "NOT_FOUND"))
    routerStore.search = { role: "role-0" }
    render(<RolesPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("checkbox", { name: "Workspace: Read" }))
    fireEvent.click(screen.getByRole("button", { name: "Save" }))

    await vi.waitFor(() => expect(screen.getByText("Resource not found.")).toBeTruthy())
    expect(screen.queryByRole("alertdialog")).toBeNull()
  })

  it("selects the role named in the URL", () => {
    routerStore.search = { role: "role-1" }
    render(<RolesPage workspaceSlug="acme" />)

    expect(screen.getByText("Viewer", { selector: '[data-slot="card-title"]' })).toBeTruthy()
  })

  it("falls back to the first role when the URL role no longer exists", () => {
    routerStore.search = { role: "role-gone" }
    render(<RolesPage workspaceSlug="acme" />)

    expect(screen.getByText("Owner", { selector: '[data-slot="card-title"]' })).toBeTruthy()
  })

  it("writes the picked role to the URL as a new entry", () => {
    render(<RolesPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("button", { name: /Viewer/ }))

    expect(routerStore.search).toEqual({ role: "role-1" })
    expect(screen.getByText("Viewer", { selector: '[data-slot="card-title"]' })).toBeTruthy()
  })
})
