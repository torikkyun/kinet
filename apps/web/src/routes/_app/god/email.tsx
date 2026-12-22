import { createFileRoute } from "@tanstack/react-router"

import { GodEmailPage } from "@/features/godmode/god-email-page"

export const Route = createFileRoute("/_app/god/email")({
  component: GodEmailPage,
})
