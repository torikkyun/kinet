import { createFileRoute } from "@tanstack/react-router"

import { GodUsersPage } from "@/features/godmode/god-users-page"

export const Route = createFileRoute("/_app/god/users")({
  component: GodUsersPage,
})
