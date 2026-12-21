import { createFileRoute } from "@tanstack/react-router"

import { GodWorkspacesPage } from "@/features/workspaces/god-workspaces-page"

export const Route = createFileRoute("/_app/god/workspaces")({
  component: GodWorkspacesPage,
})
