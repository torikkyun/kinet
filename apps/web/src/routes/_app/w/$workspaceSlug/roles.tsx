import { createFileRoute } from "@tanstack/react-router";

import { RolesPage } from "@/features/roles/roles-page";

export const Route = createFileRoute("/_app/w/$workspaceSlug/roles")({
  component: RolesRoute,
});

function RolesRoute() {
  const { workspaceSlug } = Route.useParams();
  return <RolesPage workspaceSlug={workspaceSlug} />;
}
