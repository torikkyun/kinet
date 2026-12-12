import { useEffect, useRef } from "react"

export function parseTokenHash(hash: string): string | null {
  const params = new URLSearchParams(hash.replace(/^#/, ""))
  const token = params.get("token")?.trim()
  return token ? token : null
}

// Đọc token ở #token= một lần lúc mount, sau đó bỏ khỏi thanh địa chỉ.
export function useHashToken(): { ready: boolean; token: string | null } {
  const tokenRef = useRef<string | null | undefined>(undefined)
  if (tokenRef.current === undefined) {
    tokenRef.current = typeof window === "undefined" ? null : parseTokenHash(window.location.hash)
  }
  const token = tokenRef.current

  useEffect(() => {
    if (!token) return
    window.history.replaceState(
      window.history.state,
      "",
      window.location.pathname + window.location.search
    )
  }, [token])

  return { ready: true, token }
}
