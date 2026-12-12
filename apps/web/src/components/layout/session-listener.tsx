import { useEffect } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"

import { UNAUTHORIZED_EVENT } from "@/api/client"
import { isAuthPath } from "@/lib/redirect"

// K14 + hết phiên giữa chừng: API chỉ phát sự kiện cho UNAUTHENTICATED.
export function SessionListener() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  useEffect(() => {
    const onUnauthorized = () => {
      if (isAuthPath(window.location.pathname)) return
      // C1: xóa cache sau khi đã chuyển trang, không xóa trước.
      void navigate({
        to: "/login",
        search: { redirect: window.location.pathname + window.location.search },
        replace: true,
      }).then(() => queryClient.clear())
    }

    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
  }, [navigate, queryClient])

  return null
}
