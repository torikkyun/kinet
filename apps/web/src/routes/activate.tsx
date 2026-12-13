import { createFileRoute } from "@tanstack/react-router"

import { ActivatePage } from "@/features/auth/activate-page"

export const Route = createFileRoute("/activate")({
  ssr: false,
  component: ActivatePage,
})
