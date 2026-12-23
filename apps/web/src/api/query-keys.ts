// Query key dùng chung; feature tự thêm key theo phạm vi của mình.
export const queryKeys = {
  me: ["me"] as const,
  setup: ["setup"] as const,
  workspaces: ["workspaces"] as const,
  godWorkspaces: ["godmode", "workspaces"] as const,
  godUsers: ["godmode", "users"] as const,
  instanceSettings: ["instance", "settings"] as const,
  instanceSmtp: ["instance", "smtp"] as const,
  instanceFailedEmails: ["instance", "failed-emails"] as const,
  instanceEmailTemplates: ["instance", "email-templates"] as const,
  workspace: (slug: string) => ["workspaces", slug] as const,
  workspaceMembers: (slug: string) => ["workspaces", slug, "members"] as const,
  workspaceRoles: (slug: string) => ["workspaces", slug, "roles"] as const,
  projects: (slug: string) => ["workspaces", slug, "projects"] as const,
  projectList: (slug: string, includeArchived = false) =>
    [
      "workspaces",
      slug,
      "projects",
      "list",
      includeArchived ? "archived" : "active",
    ] as const,
  project: (slug: string, key: string) =>
    ["workspaces", slug, "projects", key] as const,
  projectMembers: (slug: string, key: string) =>
    ["workspaces", slug, "projects", key, "members"] as const,
  assignableRoles: (slug: string, projectKey?: string) =>
    ["workspaces", slug, "assignable-roles", projectKey ?? null] as const,
  permissionCatalog: ["permission-catalog"] as const,
}
