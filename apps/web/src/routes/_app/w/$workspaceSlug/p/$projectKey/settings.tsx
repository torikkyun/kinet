import { createFileRoute } from "@tanstack/react-router"

import { ProjectSettingsPage } from "@/features/workspaces/project-settings-page"

export const Route = createFileRoute("/_app/w/$workspaceSlug/p/$projectKey/settings")({
  component: ProjectSettingsRoute,
})

function ProjectSettingsRoute() {
  const { workspaceSlug, projectKey } = Route.useParams()
  return <ProjectSettingsPage workspaceSlug={workspaceSlug} projectKey={projectKey} />
}
