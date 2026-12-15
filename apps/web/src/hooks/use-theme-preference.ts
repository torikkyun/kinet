import { useEffect, useState } from "react"

import {
  getThemePreference,
  setThemePreference,
  THEME_PREFERENCE_EVENT,
  THEME_STORAGE_KEY,
  type ThemePreference
} from "@/lib/theme"

export function useThemePreference() {
  const [preference, setPreference] = useState(getThemePreference)

  useEffect(() => {
    function updatePreference() {
      setPreference(getThemePreference())
    }

    function onStorage(event: StorageEvent) {
      if (event.key === THEME_STORAGE_KEY) updatePreference()
    }

    window.addEventListener("storage", onStorage)
    window.addEventListener(THEME_PREFERENCE_EVENT, updatePreference)
    return () => {
      window.removeEventListener("storage", onStorage)
      window.removeEventListener(THEME_PREFERENCE_EVENT, updatePreference)
    }
  }, [])

  return {
    preference,
    setPreference: (next: ThemePreference) => {
      setThemePreference(next)
      setPreference(next)
    }
  }
}
