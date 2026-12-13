import { createFileRoute } from "@tanstack/react-router"

import { ResetPage } from "@/features/auth/reset-page"

export const Route = createFileRoute("/reset")({
  ssr: false,
  component: ResetPage,
})
