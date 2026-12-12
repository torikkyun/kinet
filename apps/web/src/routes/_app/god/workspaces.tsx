import { createFileRoute } from "@tanstack/react-router"

import { ComingSoonPage } from "@/features/coming-soon/coming-soon-page"

export const Route = createFileRoute("/_app/god/workspaces")({
  component: () => <ComingSoonPage titleKey="godNav.workspaces" />,
})
