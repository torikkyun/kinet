import { createFileRoute } from "@tanstack/react-router"

import { MembersPage } from "@/features/members/members-page"

export const Route = createFileRoute("/_app/w/$workspaceSlug/members")({
  component: WorkspaceMembersRoute,
})

function WorkspaceMembersRoute() {
  const { workspaceSlug } = Route.useParams()
  return <MembersPage workspaceSlug={workspaceSlug} />
}
