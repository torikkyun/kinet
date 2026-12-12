import { createFileRoute } from "@tanstack/react-router"

import { AppLayout } from "@/components/layout/app-layout"
import { NotFound } from "@/components/not-found"

// Guard nằm trong AppLayout: use-me + UNAUTHENTICATED chuyển về /login hoặc /setup.
export const Route = createFileRoute("/_app")({
  ssr: false,
  component: AppLayout,
  notFoundComponent: NotFound,
})
