import { createFileRoute } from "@tanstack/react-router"

import { AppLayout } from "@/components/layout/app-layout"

// TODO(M1): chặn route khi chưa đăng nhập (use-me + 401 chuyển về /login).
export const Route = createFileRoute("/_app")({
  ssr: false,
  component: AppLayout,
})
