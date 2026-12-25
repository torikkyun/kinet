import type { ReactNode } from "react"
import { Link } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"

export function BackToLoginButton() {
  const { t } = useTranslation()

  return (
    <Button variant="link" size="sm" nativeButton={false} render={<Link to="/login" />}>
      {t("auth.backToLogin")}
    </Button>
  )
}

export function AuthCard({
  title,
  description,
  children,
  footer,
}: {
  title: string
  description?: string
  children?: ReactNode
  footer?: ReactNode
}) {
  return (
    <div className="flex min-h-svh items-center justify-center p-6">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle>{title}</CardTitle>
          {description && <CardDescription>{description}</CardDescription>}
        </CardHeader>
        {children && (
          <CardContent>
            <div className="flex flex-col gap-4">{children}</div>
          </CardContent>
        )}
        {footer && <CardFooter className="text-sm text-muted-foreground">{footer}</CardFooter>}
      </Card>
    </div>
  )
}
