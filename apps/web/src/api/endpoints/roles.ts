import { api } from "@/api/client";
import { loadAllPages } from "@/api/cursor";
import type { components } from "@/api/schema.gen";

export type WorkspaceRole = components["schemas"]["RoleRead"];
export type RoleGrant = components["schemas"]["RoleGrantRead"];
export type PermissionCatalogEntry =
  components["schemas"]["PermissionCatalogRead"];

function rolesPath(workspaceSlug: string): string {
  return `/workspaces/${encodeURIComponent(workspaceSlug)}/roles`;
}

function listQuery(cursor: string | null): string {
  const params = new URLSearchParams({ limit: "200" });
  if (cursor) params.set("cursor", cursor);
  return `?${params.toString()}`;
}

export async function listRoles(
  workspaceSlug: string,
): Promise<WorkspaceRole[]> {
  const path = rolesPath(workspaceSlug);
  return loadAllPages<WorkspaceRole>((cursor) =>
    api<components["schemas"]["RoleList"]>(`${path}${listQuery(cursor)}`),
  );
}

export async function listPermissionCatalog(): Promise<
  PermissionCatalogEntry[]
> {
  return loadAllPages<PermissionCatalogEntry>((cursor) =>
    api<components["schemas"]["PermissionCatalogList"]>(
      `/permission-catalog${listQuery(cursor)}`,
    ),
  );
}
