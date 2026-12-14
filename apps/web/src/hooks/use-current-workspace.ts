import { useEffect } from "react"
import { useParams } from "@tanstack/react-router"

import { useWorkspaces } from "@/hooks/use-workspaces"

const LAST_WORKSPACE_KEY = "kinet_current_workspace"

export function useCurrentWorkspace() {
  const params = useParams({ strict: false }) as { workspaceSlug?: string }
  const workspaces = useWorkspaces()
  const items = workspaces.data?.items ?? []
  const slug = params.workspaceSlug
  const lastSlug =
    typeof window === "undefined" ? null : window.localStorage.getItem(LAST_WORKSPACE_KEY)
  const workspace = slug
    ? items.find((item) => item.slug === slug)
    : (items.find((item) => item.slug === lastSlug) ?? items[0])

  useEffect(() => {
    if (slug && workspace?.slug === slug) {
      window.localStorage.setItem(LAST_WORKSPACE_KEY, slug)
    }
  }, [slug, workspace?.slug])

  return { workspace, workspaces }
}
