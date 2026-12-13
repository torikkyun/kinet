import { createFileRoute } from "@tanstack/react-router"

import { NotFound } from "@/components/not-found"
import { WorkspaceLayout } from "@/components/layout/workspace-layout"

export const Route = createFileRoute("/_app/w/$workspaceSlug")({
  component: WorkspaceLayout,
  notFoundComponent: NotFound,
})
