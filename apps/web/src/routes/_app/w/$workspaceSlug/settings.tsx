import { createFileRoute } from "@tanstack/react-router"

import { WorkspaceSettingsPage } from "@/features/workspaces/workspace-settings-page"

export const Route = createFileRoute("/_app/w/$workspaceSlug/settings")({
  component: function WorkspaceSettingsRoute() {
    const { workspaceSlug } = Route.useParams()
    return <WorkspaceSettingsPage workspaceSlug={workspaceSlug} />
  },
})
