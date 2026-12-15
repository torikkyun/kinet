export const THEME_PREFERENCES = ["system", "light", "dark"] as const
export type ThemePreference = (typeof THEME_PREFERENCES)[number]

export const THEME_STORAGE_KEY = "kinet_theme"
export const THEME_PREFERENCE_EVENT = "kinet:theme-preference-change"

export const THEME_INIT_SCRIPT = `const preference = localStorage.getItem("${THEME_STORAGE_KEY}"); document.documentElement.classList.toggle("dark", preference === "dark" || (preference !== "light" && matchMedia("(prefers-color-scheme: dark)").matches));`

export function isThemePreference(value: unknown): value is ThemePreference {
  return typeof value === "string" && (THEME_PREFERENCES as readonly string[]).includes(value)
}

export function getThemePreference(): ThemePreference {
  if (typeof window === "undefined") return "system"
  const stored = window.localStorage.getItem(THEME_STORAGE_KEY)
  return isThemePreference(stored) ? stored : "system"
}

export function applyThemePreference(preference = getThemePreference()) {
  if (typeof document === "undefined") return
  const dark =
    preference === "dark" ||
    (preference === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches)
  document.documentElement.classList.toggle("dark", dark)
}

export function setThemePreference(preference: ThemePreference) {
  window.localStorage.setItem(THEME_STORAGE_KEY, preference)
  applyThemePreference(preference)
  window.dispatchEvent(new Event(THEME_PREFERENCE_EVENT))
}
