import { useEffect } from "react"
import { useNavigate } from "@tanstack/react-router"

import { UNAUTHORIZED_EVENT } from "@/api/client"
import { isAuthPath } from "@/lib/redirect"

// K14 + hết phiên giữa chừng: API chỉ phát sự kiện cho UNAUTHENTICATED.
export function SessionListener() {
  const navigate = useNavigate()

  useEffect(() => {
    const onUnauthorized = () => {
      if (isAuthPath(window.location.pathname)) return
      void navigate({
        to: "/login",
        search: { redirect: window.location.pathname },
        replace: true,
      })
    }

    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
  }, [navigate])

  return null
}
