import { createFileRoute } from "@tanstack/react-router"

import { NotFound } from "@/components/not-found"
import { GodmodeLayout } from "@/components/layout/godmode-layout"

export const Route = createFileRoute("/_app/god")({
  component: GodmodeLayout,
  notFoundComponent: NotFound,
})
