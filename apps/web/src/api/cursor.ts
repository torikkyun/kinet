type CursorPage<T> = {
  items: T[]
  next_cursor?: string | null
}

// Spread into useInfiniteQuery for endpoints that return a CursorPage.
export const cursorPageParams = {
  initialPageParam: null as string | null,
  getNextPageParam: (lastPage: { next_cursor?: string | null }) =>
    lastPage.next_cursor ?? undefined,
}

export async function loadAllPages<T>(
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
