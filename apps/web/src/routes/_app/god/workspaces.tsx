import { createFileRoute } from "@tanstack/react-router"

import { GodWorkspacesPage } from "@/features/workspaces/god-workspaces-page"
import { validateArchivedSearch } from "@/lib/url-search"

export const Route = createFileRoute("/_app/god/workspaces")({
  validateSearch: validateArchivedSearch,
  component: GodWorkspacesPage,
})
