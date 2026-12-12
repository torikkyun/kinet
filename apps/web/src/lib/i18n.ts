import i18n from "i18next"
import { initReactI18next } from "react-i18next"

import en from "@/locales/en.json"
import vi from "@/locales/vi.json"

export const LANGUAGES = ["vi", "en"] as const
export type Language = (typeof LANGUAGES)[number]

export const DEFAULT_LANGUAGE: Language = "vi"
const LANGUAGE_STORAGE_KEY = "kinet_language"

export function isLanguage(value: unknown): value is Language {
  return typeof value === "string" && (LANGUAGES as readonly string[]).includes(value)
}

export function getStoredLanguage(): Language {
  if (typeof window === "undefined") return DEFAULT_LANGUAGE
  const stored = window.localStorage.getItem(LANGUAGE_STORAGE_KEY)
  return isLanguage(stored) ? stored : DEFAULT_LANGUAGE
}

void i18n.use(initReactI18next).init({
  resources: {
    vi: { translation: vi },
    en: { translation: en },
  },
  lng: DEFAULT_LANGUAGE,
  fallbackLng: DEFAULT_LANGUAGE,
  supportedLngs: LANGUAGES,
  initAsync: false,
  interpolation: { escapeValue: false },
  react: { useSuspense: false },
})

// Ngôn ngữ đang dùng; khi đã đăng nhập thì useMe gọi hàm này theo User.locale.
export function setLanguage(language: Language) {
  if (typeof window !== "undefined") {
    window.localStorage.setItem(LANGUAGE_STORAGE_KEY, language)
  }
  if (language !== i18n.language) void i18n.changeLanguage(language)
}

// Gọi sau khi hydrate để HTML server luôn khớp lần render đầu (mặc định vi).
export function applyStoredLanguage() {
  const stored = getStoredLanguage()
  if (stored !== i18n.language) void i18n.changeLanguage(stored)
}

export { i18n }
