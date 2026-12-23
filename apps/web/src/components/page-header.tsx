import type { ReactNode, RefObject } from "react"

export function PageHeader({
  title,
  description,
  children,
  titleRef,
}: {
  title: string
  description?: string
  children?: ReactNode
  titleRef?: RefObject<HTMLHeadingElement | null>
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="flex flex-col gap-1">
        <h1
          ref={titleRef}
          tabIndex={titleRef ? -1 : undefined}
          className="text-2xl font-semibold tracking-tight focus:outline-none"
        >
          {title}
        </h1>
        {description && <p className="text-sm text-muted-foreground">{description}</p>}
      </div>
      {children}
    </div>
  )
}
