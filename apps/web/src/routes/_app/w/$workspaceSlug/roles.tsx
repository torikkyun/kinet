import { createFileRoute } from "@tanstack/react-router"

import { RolesPage } from "@/features/roles/roles-page"
import { validateRoleSearch } from "@/lib/url-search"

export const Route = createFileRoute("/_app/w/$workspaceSlug/roles")({
  validateSearch: validateRoleSearch,
  component: RolesRoute,
})

function RolesRoute() {
  const { workspaceSlug } = Route.useParams()
  return <RolesPage workspaceSlug={workspaceSlug} />
}
