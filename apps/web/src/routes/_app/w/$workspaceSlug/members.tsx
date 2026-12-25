import { createFileRoute } from "@tanstack/react-router"

import { MembersPage } from "@/features/members/members-page"
import { validateQuerySearch } from "@/lib/url-search"

export const Route = createFileRoute("/_app/w/$workspaceSlug/members")({
  validateSearch: validateQuerySearch,
  component: WorkspaceMembersRoute,
})

function WorkspaceMembersRoute() {
  const { workspaceSlug } = Route.useParams()
  return <MembersPage workspaceSlug={workspaceSlug} />
}
