import { useEffect, useState } from "react"

export function parseTokenHash(hash: string): string | null {
  const params = new URLSearchParams(hash.replace(/^#/, ""))
  const token = params.get("token")?.trim()
  return token ? token : null
}

// Đọc token ở #token= lúc mount và mỗi lần hash đổi, rồi bỏ khỏi thanh địa chỉ.
export function useHashToken(): { token: string | null } {
  const [token, setToken] = useState<string | null>(() =>
    typeof window === "undefined" ? null : parseTokenHash(window.location.hash)
  )

  useEffect(() => {
    const readToken = () => {
      const next = parseTokenHash(window.location.hash)
      if (!next) return
      setToken(next)
      window.history.replaceState(
        window.history.state,
        "",
        window.location.pathname + window.location.search
      )
    }

    readToken()
    window.addEventListener("hashchange", readToken)
    return () => window.removeEventListener("hashchange", readToken)
  }, [])

  return { token }
}
