import { useEffect, useState } from "react"

import {
  getThemePreference,
  setThemePreference,
  THEME_STORAGE_KEY,
  type ThemePreference
} from "@/lib/theme"

export function useThemePreference() {
  const [preference, setPreference] = useState(getThemePreference)

  useEffect(() => {
    function onStorage(event: StorageEvent) {
      if (event.key === THEME_STORAGE_KEY) setPreference(getThemePreference())
    }

    window.addEventListener("storage", onStorage)
    return () => window.removeEventListener("storage", onStorage)
  }, [])

  return {
    preference,
    setPreference: (next: ThemePreference) => {
      setThemePreference(next)
      setPreference(next)
    }
  }
}
