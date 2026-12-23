import { useRef, useState } from "react"
import { ArchiveIcon, ArchiveRestoreIcon } from "lucide-react"
import { useTranslation } from "react-i18next"

import { ErrorAlert } from "@/components/error-alert"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"

export function ArchiveCard({
  title,
  description,
  archived,
  archivePending,
  unarchivePending,
  archiveError,
  unarchiveError,
  onArchive,
  onUnarchive,
  onOpenArchive,
  confirmTitle,
  confirmDescription,
  hasUnsavedChanges,
  note,
}: {
  title: string
  description: string
  archived: boolean
  archivePending: boolean
  unarchivePending: boolean
  archiveError: unknown
  unarchiveError: unknown
  onArchive: () => Promise<boolean>
  onUnarchive: () => Promise<void>
  onOpenArchive: () => void
  confirmTitle: string
  confirmDescription: string
  hasUnsavedChanges: boolean
  note?: string
}) {
  const { t } = useTranslation()
  const [confirmOpen, setConfirmOpen] = useState(false)
  const archiveInFlight = useRef(false)
  const unarchiveInFlight = useRef(false)

  async function archive() {
    if (archiveInFlight.current) return
    archiveInFlight.current = true
    try {
      if (await onArchive()) setConfirmOpen(false)
    } finally {
      archiveInFlight.current = false
    }
  }

  async function unarchive() {
    if (unarchiveInFlight.current) return
    unarchiveInFlight.current = true
    try {
      await onUnarchive()
    } finally {
      unarchiveInFlight.current = false
    }
  }

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>{title}</CardTitle>
          <CardDescription>{description}</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center gap-3">
              {archived ? (
                <>
                  <Button
                    type="button"
                    variant="outline"
                    disabled={unarchivePending}
                    onClick={() => void unarchive()}
                  >
                    <ArchiveRestoreIcon data-icon="inline-start" />
                    {unarchivePending ? t("archive.unarchiving") : t("archive.unarchive")}
                  </Button>
                  {note && <p className="text-sm text-muted-foreground">{note}</p>}
                </>
              ) : (
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    onOpenArchive()
                    setConfirmOpen(true)
                  }}
                >
                  <ArchiveIcon data-icon="inline-start" />
                  {t("archive.archive")}
                </Button>
              )}
            </div>
            {archived && unarchiveError != null && <ErrorAlert error={unarchiveError} />}
          </div>
        </CardContent>
      </Card>
      <AlertDialog
        open={confirmOpen}
        onOpenChange={(open) => {
          if (!open && !archivePending) setConfirmOpen(false)
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{confirmTitle}</AlertDialogTitle>
            <AlertDialogDescription>
              {confirmDescription}
              {hasUnsavedChanges && (
                <span className="mt-2 block font-medium text-foreground">
                  {t("archive.unsavedDiscarded")}
                </span>
              )}
            </AlertDialogDescription>
          </AlertDialogHeader>
          {archiveError != null && <ErrorAlert error={archiveError} />}
          <AlertDialogFooter className="mt-4">
            <AlertDialogCancel disabled={archivePending}>
              {t("archive.cancel")}
            </AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              disabled={archivePending}
              onClick={() => void archive()}
            >
              {archivePending ? t("archive.archiving") : t("archive.archive")}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
