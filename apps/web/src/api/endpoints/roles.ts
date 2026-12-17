import { api } from "@/api/client";
import { loadAllPages } from "@/api/cursor";
import type { components } from "@/api/schema.gen";

export type WorkspaceRole = components["schemas"]["RoleRead"];
export type RoleGrant = components["schemas"]["RoleGrantRead"];
export type RoleGrantInput = components["schemas"]["RoleGrantInput"];
export type RoleCreate = components["schemas"]["RoleCreate"];
export type RoleUpdate = components["schemas"]["RoleUpdate"];
export type RoleClone = components["schemas"]["RoleClone"];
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

export function createRole(
  workspaceSlug: string,
  input: RoleCreate,
): Promise<WorkspaceRole> {
  return api<WorkspaceRole>(rolesPath(workspaceSlug), {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function updateRole(
  workspaceSlug: string,
  roleId: string,
  input: RoleUpdate,
): Promise<WorkspaceRole> {
  return api<WorkspaceRole>(
    `${rolesPath(workspaceSlug)}/${encodeURIComponent(roleId)}`,
    {
      method: "PATCH",
      body: JSON.stringify(input),
    },
  );
}

export function cloneRole(
  workspaceSlug: string,
  roleId: string,
  input: RoleClone,
): Promise<WorkspaceRole> {
  return api<WorkspaceRole>(
    `${rolesPath(workspaceSlug)}/${encodeURIComponent(roleId)}/clone`,
    {
      method: "POST",
      body: JSON.stringify(input),
    },
  );
}

export function deleteRole(workspaceSlug: string, roleId: string): Promise<void> {
  return api<void>(
    `${rolesPath(workspaceSlug)}/${encodeURIComponent(roleId)}`,
    { method: "DELETE" },
  );
}

export function replaceRoleGrants(
  workspaceSlug: string,
  roleId: string,
  grants: RoleGrantInput[],
): Promise<WorkspaceRole> {
  return api<WorkspaceRole>(
    `${rolesPath(workspaceSlug)}/${encodeURIComponent(roleId)}/grants`,
    {
      method: "PUT",
      body: JSON.stringify({ grants }),
    },
  );
}
