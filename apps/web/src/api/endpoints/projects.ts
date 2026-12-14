import { api } from "@/api/client"
import type { components } from "@/api/schema.gen"

export type Project = components["schemas"]["ProjectRead"]
export type ProjectList = components["schemas"]["ProjectList"]
export type ProjectCreate = components["schemas"]["ProjectCreate"]
export type ProjectUpdate = components["schemas"]["ProjectUpdate"]
export type ProjectMember = components["schemas"]["ProjectMemberRead"]
export type ProjectMemberList = components["schemas"]["ProjectMemberList"]
export type AssignableRole = components["schemas"]["AssignableRoleRead"]
export type AssignableRoleList = components["schemas"]["AssignableRoleList"]
export type OverridePut = components["schemas"]["OverridePut"]

type CursorPage<T> = {
  items: T[]
  next_cursor?: string | null
}

async function loadAllPages<T>(
  loadPage: (cursor: string | null) => Promise<CursorPage<T>>,
): Promise<T[]> {
  const items: T[] = []
  let cursor: string | null = null

  do {
    const page = await loadPage(cursor)
    items.push(...page.items)
    cursor = page.next_cursor ?? null
  } while (cursor)

  return items
}

function listQuery(cursor: string | null, projectKey?: string): string {
  const params = new URLSearchParams({ limit: "200" })
  if (cursor) params.set("cursor", cursor)
  if (projectKey) params.set("project", projectKey)
  return `?${params.toString()}`
}

function projectPath(workspaceSlug: string, projectKey?: string): string {
  const path = `/workspaces/${encodeURIComponent(workspaceSlug)}/projects`
  return projectKey ? `${path}/${encodeURIComponent(projectKey)}` : path
}

export async function listProjects(workspaceSlug: string): Promise<ProjectList> {
  const items = await loadAllPages<Project>((cursor) =>
    api<ProjectList>(`${projectPath(workspaceSlug)}${listQuery(cursor)}`),
  )
  return { items, next_cursor: null }
}

export function createProject(workspaceSlug: string, input: ProjectCreate): Promise<Project> {
  return api<Project>(projectPath(workspaceSlug), {
    method: "POST",
    body: JSON.stringify(input),
  })
}

export function getProject(workspaceSlug: string, projectKey: string): Promise<Project> {
  return api<Project>(projectPath(workspaceSlug, projectKey))
}

export function updateProject(
  workspaceSlug: string,
  projectKey: string,
  input: ProjectUpdate,
): Promise<Project> {
  return api<Project>(projectPath(workspaceSlug, projectKey), {
    method: "PATCH",
    body: JSON.stringify(input),
  })
}

export async function listProjectMembers(
  workspaceSlug: string,
  projectKey: string,
): Promise<ProjectMemberList> {
  const path = `${projectPath(workspaceSlug, projectKey)}/members`
  const items = await loadAllPages<ProjectMember>((cursor) =>
    api<ProjectMemberList>(`${path}${listQuery(cursor)}`),
  )
  return { items, next_cursor: null }
}

export function updateProjectMember(
  workspaceSlug: string,
  projectKey: string,
  userId: string,
  input: OverridePut,
): Promise<ProjectMember> {
  return api<ProjectMember>(
    `${projectPath(workspaceSlug, projectKey)}/members/${encodeURIComponent(userId)}`,
    {
      method: "PUT",
      body: JSON.stringify(input),
    },
  )
}

export function removeProjectOverride(
  workspaceSlug: string,
  projectKey: string,
  userId: string,
): Promise<void> {
  return api<void>(
    `${projectPath(workspaceSlug, projectKey)}/members/${encodeURIComponent(userId)}`,
    { method: "DELETE" },
  )
}

export async function listAssignableRoles(
  workspaceSlug: string,
  projectKey?: string,
): Promise<AssignableRoleList> {
  const path = `/workspaces/${encodeURIComponent(workspaceSlug)}/assignable-roles`
  const items = await loadAllPages<AssignableRole>((cursor) =>
    api<AssignableRoleList>(`${path}${listQuery(cursor, projectKey)}`),
  )
  return { items, next_cursor: null }
}
