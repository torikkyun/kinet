import type { ReactNode } from "react"
import { CircleAlertIcon } from "lucide-react"
import { useTranslation } from "react-i18next"

import { apiErrorMessage } from "@/api/error-message"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"

export function ErrorAlert({ error, hint }: { error: unknown; hint?: ReactNode }) {
  const { t } = useTranslation()

  return (
    <Alert variant="destructive">
      <CircleAlertIcon />
      <AlertTitle>{t("auth.errorTitle")}</AlertTitle>
      <AlertDescription>{hint ?? apiErrorMessage(error, t)}</AlertDescription>
    </Alert>
  )
}

export function ErrorRetry({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const { t } = useTranslation()

  return (
    <div className="flex flex-col items-start gap-3">
      <ErrorAlert error={error} />
      <Button variant="outline" onClick={onRetry}>
        {t("common.retry")}
      </Button>
    </div>
  )
}
