import { useState } from "react"
import { CheckIcon, CopyIcon } from "lucide-react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"

export function CopyRequestId({
  requestId,
  t,
}: {
  requestId: string
  t: ReturnType<typeof useTranslation>["t"]
}) {
  const [copied, setCopied] = useState(false)

  const copyRequestId = async () => {
    try {
      await navigator.clipboard.writeText(requestId)
      setCopied(true)
      toast.success(t("audit.requestIdCopied"))
    } catch {
      toast.error(t("audit.requestIdCopyFailed"))
    }
  }

  return (
    <div className="flex min-w-0 flex-col items-start gap-2">
      <code className="break-all font-mono text-xs">{requestId}</code>
      <Button variant="outline" size="sm" onClick={() => void copyRequestId()}>
        {copied
          ? <CheckIcon data-icon="inline-start" />
          : <CopyIcon data-icon="inline-start" />}
        {t("audit.copyRequestId")}
      </Button>
    </div>
  )
}
