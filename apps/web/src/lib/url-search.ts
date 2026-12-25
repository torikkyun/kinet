// Search params that keep list state in the address bar. A wrong value falls back to the default.

export function validateArchivedSearch(search: Record<string, unknown>): { archived?: true } {
  return search.archived === true || search.archived === "true" ? { archived: true } : {}
}

export function validateQuerySearch(search: Record<string, unknown>): { q?: string } {
  return typeof search.q === "string" && search.q.length > 0 ? { q: search.q } : {}
}

export function validateRoleSearch(search: Record<string, unknown>): { role?: string } {
  return typeof search.role === "string" && search.role.length > 0 ? { role: search.role } : {}
}
