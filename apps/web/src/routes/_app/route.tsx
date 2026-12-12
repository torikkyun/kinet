import { createFileRoute } from "@tanstack/react-router"

import { AppLayout } from "@/components/layout/app-layout"

// Guard nằm trong AppLayout: use-me + UNAUTHENTICATED chuyển về /login hoặc /setup.
export const Route = createFileRoute("/_app")({
  ssr: false,
  component: AppLayout,
})
