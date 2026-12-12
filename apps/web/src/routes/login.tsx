import { createFileRoute } from "@tanstack/react-router"

import { LoginPage } from "@/features/auth/login-page"

export const Route = createFileRoute("/login")({
  ssr: false,
  validateSearch: (search: Record<string, unknown>): { redirect?: string } => ({
    redirect: typeof search.redirect === "string" ? search.redirect : undefined,
  }),
  component: LoginPage,
})
