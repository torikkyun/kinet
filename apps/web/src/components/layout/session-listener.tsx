import { useEffect } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"

import { UNAUTHORIZED_EVENT, WORKSPACE_ACCESS_ERROR_EVENT } from "@/api/client"
import { queryKeys } from "@/api/query-keys"
import { isAuthPath } from "@/lib/redirect"

// K14 + hết phiên giữa chừng: API chỉ phát sự kiện cho UNAUTHENTICATED.
export function SessionListener() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  useEffect(() => {
    const onWorkspaceAccessError = () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.workspaces, exact: true })
    }

    const onUnauthorized = () => {
      if (isAuthPath(window.location.pathname)) return
      // R2: bỏ `me` trước khi chuyển trang, nếu không trang login thấy người cũ và đẩy ngược lại.
      queryClient.removeQueries({ queryKey: queryKeys.me })
      void navigate({
        to: "/login",
        search: { redirect: window.location.pathname + window.location.search },
        replace: true,
      }).then(() =>
        // R1: giữ `setup` vì nó không thuộc người dùng nào; xóa phần còn lại.
        queryClient.removeQueries({
          predicate: (query) => query.queryKey[0] !== queryKeys.setup[0],
        })
      )
    }

    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    window.addEventListener(WORKSPACE_ACCESS_ERROR_EVENT, onWorkspaceAccessError)
    return () => {
      window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
      window.removeEventListener(WORKSPACE_ACCESS_ERROR_EVENT, onWorkspaceAccessError)
    }
  }, [navigate, queryClient])

  return null
}
