import type { ReactNode } from "react"
import { CircleAlertIcon } from "lucide-react"
import { useTranslation } from "react-i18next"

import { apiErrorMessage } from "@/api/error-message"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"

export function ErrorAlert({ error, hint }: { error: unknown; hint?: ReactNode }) {
  const { t } = useTranslation()

  return (
    <Alert variant="destructive">
      <CircleAlertIcon />
      <AlertTitle>{t("auth.errorTitle")}</AlertTitle>
      <AlertDescription>
        <p>{apiErrorMessage(error, t)}</p>
        {hint && <p>{hint}</p>}
      </AlertDescription>
    </Alert>
  )
}
