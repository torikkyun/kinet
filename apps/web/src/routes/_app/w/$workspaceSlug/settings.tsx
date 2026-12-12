import { createFileRoute } from "@tanstack/react-router"

import { ComingSoonPage } from "@/features/coming-soon/coming-soon-page"

export const Route = createFileRoute("/_app/w/$workspaceSlug/settings")({
  component: () => <ComingSoonPage titleKey="workspaceNav.settings" />,
})
