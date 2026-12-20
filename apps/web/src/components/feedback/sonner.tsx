import type { CSSProperties } from "react"
import { useEffect, useState } from "react"
import {
  CircleCheckIcon,
  InfoIcon,
  Loader2Icon,
  OctagonXIcon,
  TriangleAlertIcon,
} from "lucide-react"
import { Toaster as Sonner, type ToasterProps } from "sonner"

import { useThemePreference } from "@/hooks/use-theme-preference"

const Toaster = (props: ToasterProps) => {
  const { preference } = useThemePreference()
  const [position, setPosition] =
    useState<ToasterProps["position"]>("bottom-left")

  useEffect(() => {
    const mobileViewport = window.matchMedia("(max-width: 768px)")
    const updatePosition = () =>
      setPosition(mobileViewport.matches ? "top-left" : "bottom-left")

    updatePosition()
    mobileViewport.addEventListener("change", updatePosition)
    return () => mobileViewport.removeEventListener("change", updatePosition)
  }, [])

  return (
    <Sonner
      theme={preference}
      position={position}
      icons={{
        success: <CircleCheckIcon className="size-4" />,
        info: <InfoIcon className="size-4" />,
        warning: <TriangleAlertIcon className="size-4" />,
        error: <OctagonXIcon className="size-4" />,
        loading: <Loader2Icon className="size-4 animate-spin" />,
      }}
      style={
        {
          "--normal-bg": "var(--popover)",
          "--normal-text": "var(--popover-foreground)",
          "--normal-border": "var(--border)",
          "--border-radius": "var(--radius)",
        } as CSSProperties
      }
      {...props}
    />
  )
}

export { Toaster }
