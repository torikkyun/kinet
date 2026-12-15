import { useEffect, useState, type ReactNode } from "react"
import { Outlet, createRootRoute, HeadContent, Scripts } from "@tanstack/react-router"
import { QueryClientProvider } from "@tanstack/react-query"
import { useTranslation } from "react-i18next"

import { i18n, applyStoredLanguage } from "@/lib/i18n"
import { applyThemePreference, THEME_INIT_SCRIPT, THEME_STORAGE_KEY } from "@/lib/theme"
import { createQueryClient } from "@/lib/query-client"
import { NotFound } from "@/components/not-found"
import { SessionListener } from "@/components/layout/session-listener"
import { Toaster } from "@/components/feedback/sonner"
import { TooltipProvider } from "@/components/ui/tooltip"
import appCss from "@/assets/styles/globals.css?url"

export const Route = createRootRoute({
  head: () => ({
    meta: [
      { charSet: "utf-8" },
      { name: "viewport", content: "width=device-width, initial-scale=1" },
      { title: i18n.t("app.title") },
    ],
    links: [{ rel: "stylesheet", href: appCss }],
  }),
  component: RootComponent,
  notFoundComponent: RootNotFound,
})

function RootNotFound() {
  return (
    <div className="flex min-h-svh">
      <NotFound />
    </div>
  )
}

function RootComponent() {
  const [queryClient] = useState(createQueryClient)

  useEffect(() => {
    // Ngôn ngữ đã lưu được áp sau khi hydrate để HTML server luôn khớp lần đầu.
    applyStoredLanguage()
  }, [])

  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)")
    const applyTheme = () => applyThemePreference()
    const onStorage = (event: StorageEvent) => {
      if (event.key === THEME_STORAGE_KEY) applyTheme()
    }
    media.addEventListener("change", applyTheme)
    window.addEventListener("storage", onStorage)
    applyTheme()
    return () => {
      media.removeEventListener("change", applyTheme)
      window.removeEventListener("storage", onStorage)
    }
  }, [])

  return (
    <RootDocument>
      <QueryClientProvider client={queryClient}>
        <TooltipProvider>
          <SessionListener />
          <Toaster />
          <Outlet />
        </TooltipProvider>
      </QueryClientProvider>
    </RootDocument>
  )
}

function RootDocument({ children }: Readonly<{ children: ReactNode }>) {
  const { i18n: instance } = useTranslation()

  return (
    <html lang={instance.language} suppressHydrationWarning>
      <head>
        <HeadContent />
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body>
        {children}
        <Scripts />
      </body>
    </html>
  )
}
