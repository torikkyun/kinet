import { createFileRoute } from "@tanstack/react-router"

import { GodSettingsPage } from "@/features/godmode/god-settings-page"

export const Route = createFileRoute("/_app/god/settings")({
  component: GodSettingsPage,
})
