export type CanMap = Record<string, boolean | readonly string[]>

export type CanResource = { can?: CanMap | null } | null | undefined

// Chỉ đọc `can` server trả về; không tự suy quyền từ role hay trạng thái khác.
export function canDo(resource: CanResource, action: string, target?: string): boolean {
  const value = resource?.can?.[action]
  if (typeof value === "boolean") return value
  if (!Array.isArray(value)) return false
  return target === undefined ? value.length > 0 : value.includes(target)
}

export function useCan(resource: CanResource) {
  return (action: string, target?: string) => canDo(resource, action, target)
}
