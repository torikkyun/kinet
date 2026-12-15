import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import {
  applyThemePreference,
  getThemePreference,
  setThemePreference,
  THEME_PREFERENCE_EVENT,
  THEME_STORAGE_KEY
} from "@/lib/theme"

describe("theme preference", () => {
  beforeEach(() => {
    window.localStorage.clear()
    document.documentElement.classList.remove("dark")
  })

  afterEach(() => vi.unstubAllGlobals())

  it("defaults to system and accepts only known stored preferences", () => {
    expect(getThemePreference()).toBe("system")
    window.localStorage.setItem(THEME_STORAGE_KEY, "sepia")
    expect(getThemePreference()).toBe("system")
    window.localStorage.setItem(THEME_STORAGE_KEY, "dark")
    expect(getThemePreference()).toBe("dark")
  })

  it("applies explicit preferences and resolves system mode from the OS", () => {
    vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches: true }))

    applyThemePreference("system")
    expect(document.documentElement.classList.contains("dark")).toBe(true)

    applyThemePreference("light")
    expect(document.documentElement.classList.contains("dark")).toBe(false)

    setThemePreference("dark")
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark")
    expect(document.documentElement.classList.contains("dark")).toBe(true)
  })

  it("notifies mounted theme consumers when the preference changes", () => {
    const listener = vi.fn()
    window.addEventListener(THEME_PREFERENCE_EVENT, listener)

    setThemePreference("dark")

    expect(listener).toHaveBeenCalledOnce()
    window.removeEventListener(THEME_PREFERENCE_EVENT, listener)
  })
})
