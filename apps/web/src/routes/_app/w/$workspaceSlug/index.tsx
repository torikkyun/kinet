import { createFileRoute } from "@tanstack/react-router"

import { ProjectsPage } from "@/features/workspaces/projects-page"
import { validateArchivedSearch } from "@/lib/url-search"

export const Route = createFileRoute("/_app/w/$workspaceSlug/")({
  validateSearch: validateArchivedSearch,
  component: ProjectsPage,
})
