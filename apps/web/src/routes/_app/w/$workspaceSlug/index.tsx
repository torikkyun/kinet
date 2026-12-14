import { createFileRoute } from "@tanstack/react-router"

import { ProjectsPage } from "@/features/workspaces/projects-page"

export const Route = createFileRoute("/_app/w/$workspaceSlug/")({
  component: ProjectsPage,
})
