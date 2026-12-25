// Search params that keep list state in the address bar. A wrong value falls back to the default.
// Each key is returned explicitly: the router merges this result with the raw query, so a dropped key would keep the raw value.

export function validateArchivedSearch(search: Record<string, unknown>): { archived?: true } {
  return { archived: search.archived === true || search.archived === "true" ? true : undefined }
}

export function validateQuerySearch(search: Record<string, unknown>): { q?: string } {
  return { q: typeof search.q === "string" && search.q.length > 0 ? search.q : undefined }
}

export function validateRoleSearch(search: Record<string, unknown>): { role?: string } {
  return { role: typeof search.role === "string" && search.role.length > 0 ? search.role : undefined }
}
