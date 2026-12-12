import { useParams } from "@tanstack/react-router"

import { useWorkspaces } from "@/hooks/use-workspaces"

// Workspace đang mở theo URL; ngoài /w/$slug thì dùng workspace đầu tiên để menu còn đích đến.
export function useCurrentWorkspace() {
  const params = useParams({ strict: false }) as { workspaceSlug?: string }
  const workspaces = useWorkspaces()
  const items = workspaces.data?.items ?? []
  const slug = params.workspaceSlug
  const workspace = slug ? items.find((item) => item.slug === slug) : items[0]

  return { workspace, workspaces }
}
