import { Outlet } from "@tanstack/react-router"

import { NotFound } from "@/components/not-found"
import { useMe } from "@/hooks/use-me"

export function GodmodeLayout() {
  const me = useMe()

  if (!me.data?.is_godmode) return <NotFound />

  return <Outlet />
}
