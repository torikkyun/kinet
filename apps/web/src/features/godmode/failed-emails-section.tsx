import { useEffect, useRef, useState } from "react"
import { Loader2Icon } from "lucide-react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
import type { FailedEmail } from "@/api/endpoints/instance"
import { apiErrorMessage } from "@/api/error-message"
import { ErrorAlert, ErrorRetry } from "@/components/error-alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"

import { useFailedEmails, useRetryFailedEmail } from "./hooks/use-failed-emails"

const LONG_ERROR_LENGTH = 80

function formatDateTime(
  value: string | null | undefined,
  language: string,
): string | null {
  if (!value) return null
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return null
  // Same format as the audit page timestamps.
  return new Intl.DateTimeFormat(language, {
    dateStyle: "medium",
    timeStyle: "medium",
  }).format(date)
}

function kindLabel(kind: string, t: ReturnType<typeof useTranslation>["t"]) {
  return t(`godEmail.failedEmails.kinds.${kind}`, { defaultValue: kind })
}

function recipientLabel(
  item: FailedEmail,
  t: ReturnType<typeof useTranslation>["t"],
) {
  return item.to_email ?? t("godEmail.failedEmails.unknownRecipient")
}

function LastError({ error, clamp }: { error: string | null; clamp: boolean }) {
  const { t } = useTranslation()
  const [expanded, setExpanded] = useState(false)
  const [overflowing, setOverflowing] = useState(false)
  const textRef = useRef<HTMLParagraphElement>(null)

  useEffect(() => {
    const element = textRef.current
    if (!clamp || expanded || !element || typeof ResizeObserver === "undefined") {
      return
    }
    const measure = () => {
      if (element.scrollHeight > element.clientHeight + 1) {
        setOverflowing(true)
      }
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(element)
    return () => observer.disconnect()
  }, [clamp, expanded, error])

  if (!error) {
    return (
      <span className="text-muted-foreground">
        {t("godEmail.failedEmails.noError")}
      </span>
    )
  }

  const canExpand =
    clamp &&
    (error.length > LONG_ERROR_LENGTH ||
      error.includes("\n") ||
      overflowing)
  const textClass =
    !clamp || expanded
      ? "whitespace-pre-wrap break-words [overflow-wrap:anywhere]"
      : "line-clamp-2 break-words [overflow-wrap:anywhere]"

  return (
    <div className="min-w-0">
      <p ref={textRef} title={error} className={textClass}>
        {error}
      </p>
      {canExpand && (
        <Button
          type="button"
          variant="link"
          size="xs"
          aria-expanded={expanded}
          onClick={() => setExpanded((value) => !value)}
        >
          {expanded
            ? t("godEmail.failedEmails.showLess")
            : t("godEmail.failedEmails.showFull")}
        </Button>
      )}
    </div>
  )
}

function StatusBadge({ status }: { status: FailedEmail["status"] }) {
  const { t } = useTranslation()
  let variant: "destructive" | "secondary" | "outline" = "outline"
  if (status === "failed") variant = "destructive"
  else if (status === "pending") variant = "secondary"

  return (
    <Badge variant={variant}>
      {t(`godEmail.failedEmails.statuses.${status}`, { defaultValue: status })}
    </Badge>
  )
}

function RetryButton({
  item,
  pending,
  onRetry,
}: {
  item: FailedEmail
  pending: boolean
  onRetry: (item: FailedEmail) => void
}) {
  const { t } = useTranslation()
  const recipient = recipientLabel(item, t)

  return (
    <Button
      type="button"
      variant="outline"
      size="sm"
      disabled={pending}
      aria-label={t("godEmail.failedEmails.retryFor", { recipient })}
      aria-busy={pending || undefined}
      onClick={() => onRetry(item)}
    >
      {pending ? (
        <Loader2Icon
          data-icon="inline-start"
          className="animate-spin"
          aria-hidden="true"
        />
      ) : (
        t("godEmail.failedEmails.retry")
      )}
    </Button>
  )
}

function FailedEmailRow({
  item,
  pending,
  language,
  onRetry,
}: {
  item: FailedEmail
  pending: boolean
  language: string
  onRetry: (item: FailedEmail) => void
}) {
  const { t } = useTranslation()
  const recipient = recipientLabel(item, t)
  const nextAttempt =
    formatDateTime(item.next_attempt_at, language) ??
    t("godEmail.failedEmails.notAvailable")
  const createdAt =
    formatDateTime(item.created_at, language) ??
    t("godEmail.failedEmails.notAvailable")

  return (
    <TableRow>
      <TableCell className="w-24 min-w-24 whitespace-normal">
        <span className="font-medium">{kindLabel(item.kind, t)}</span>
      </TableCell>
      <TableCell className="w-48 min-w-48 whitespace-normal">
        <span
          className={
            item.to_email
              ? "break-all"
              : "break-words text-muted-foreground"
          }
        >
          {recipient}
        </span>
      </TableCell>
      <TableCell className="w-16 min-w-16 whitespace-normal">
        {item.attempts}
      </TableCell>
      <TableCell className="whitespace-normal">
        <LastError error={item.last_error ?? null} clamp />
      </TableCell>
      <TableCell className="w-36 min-w-36 whitespace-normal">
        <StatusBadge status={item.status} />
      </TableCell>
      <TableCell className="w-32 min-w-32 whitespace-normal">
        {nextAttempt}
      </TableCell>
      <TableCell className="w-32 min-w-32 whitespace-normal">
        {createdAt}
      </TableCell>
      <TableCell className="w-24 min-w-24 whitespace-normal text-right">
        <RetryButton item={item} pending={pending} onRetry={onRetry} />
      </TableCell>
    </TableRow>
  )
}

function MobileFailedEmailCard({
  item,
  pending,
  language,
  onRetry,
}: {
  item: FailedEmail
  pending: boolean
  language: string
  onRetry: (item: FailedEmail) => void
}) {
  const { t } = useTranslation()
  const recipient = recipientLabel(item, t)
  const nextAttempt =
    formatDateTime(item.next_attempt_at, language) ??
    t("godEmail.failedEmails.notAvailable")
  const createdAt =
    formatDateTime(item.created_at, language) ??
    t("godEmail.failedEmails.notAvailable")

  return (
    <article className="flex min-w-0 flex-col gap-3 rounded-lg border p-4">
      <div className="flex min-w-0 items-start justify-between gap-3">
        <div className="grid min-w-0 gap-1">
          <span className="break-words font-medium">
            {kindLabel(item.kind, t)}
          </span>
          <span
            className={
              item.to_email
                ? "break-all text-sm text-muted-foreground"
                : "break-words text-sm text-muted-foreground"
            }
          >
            {recipient}
          </span>
        </div>
        <RetryButton item={item} pending={pending} onRetry={onRetry} />
      </div>
      <StatusBadge status={item.status} />
      <dl className="grid min-w-0 grid-cols-2 gap-x-4 gap-y-2 text-sm">
        <div className="flex min-w-0 flex-col gap-0.5">
          <dt className="text-xs text-muted-foreground">
            {t("godEmail.failedEmails.columns.attempts")}
          </dt>
          <dd>{item.attempts}</dd>
        </div>
        <div className="flex min-w-0 flex-col gap-0.5">
          <dt className="text-xs text-muted-foreground">
            {t("godEmail.failedEmails.columns.nextAttempt")}
          </dt>
          <dd className="break-words">{nextAttempt}</dd>
        </div>
        <div className="flex min-w-0 flex-col gap-0.5">
          <dt className="text-xs text-muted-foreground">
            {t("godEmail.failedEmails.columns.createdAt")}
          </dt>
          <dd className="break-words">{createdAt}</dd>
        </div>
      </dl>
      <div className="flex min-w-0 flex-col gap-0.5 text-sm">
        <span className="text-xs text-muted-foreground">
          {t("godEmail.failedEmails.columns.lastError")}
        </span>
        <LastError error={item.last_error ?? null} clamp />
      </div>
    </article>
  )
}

export function FailedEmailsSection() {
  const { t, i18n } = useTranslation()
  const emails = useFailedEmails()
  const retryEmail = useRetryFailedEmail()
  const inFlight = useRef<Set<string>>(new Set())
  const [retryingIds, setRetryingIds] = useState<ReadonlySet<string>>(new Set())
  const items = emails.data?.pages.flatMap((page) => page.items) ?? []

  async function retry(item: FailedEmail) {
    if (inFlight.current.has(item.id)) return

    inFlight.current.add(item.id)
    setRetryingIds((current) => new Set(current).add(item.id))
    try {
      await retryEmail.mutateAsync(item.id)
      toast.success(t("godEmail.failedEmails.retryQueued"))
    } catch (error) {
      if (error instanceof ApiError && error.code === "CONFLICT") {
        toast.error(t("godEmail.failedEmails.conflict"))
      } else if (error instanceof ApiError && error.code === "NOT_FOUND") {
        toast.error(t("godEmail.failedEmails.notFound"))
      } else if (
        error instanceof ApiError &&
        error.code === "SMTP_NOT_CONFIGURED"
      ) {
        toast.error(t("godEmail.failedEmails.smtpNotConfigured"))
      } else {
        toast.error(apiErrorMessage(error, t))
      }
    } finally {
      inFlight.current.delete(item.id)
      setRetryingIds((current) => {
        const next = new Set(current)
        next.delete(item.id)
        return next
      })
    }
  }

  if (!emails.data) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>{t("godEmail.failedEmails.title")}</CardTitle>
          <CardDescription>
            {t("godEmail.failedEmails.cardDescription")}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {emails.isError ? (
            <ErrorRetry error={emails.error} onRetry={() => void emails.refetch()} />
          ) : (
            <div className="flex flex-col gap-3">
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
            </div>
          )}
        </CardContent>
      </Card>
    )
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("godEmail.failedEmails.title")}</CardTitle>
        <CardDescription>
          {t("godEmail.failedEmails.cardDescription")}
        </CardDescription>
      </CardHeader>
      <CardContent>
        {items.length === 0 ? (
          <Empty>
            <EmptyHeader>
              <EmptyTitle>
                {t("godEmail.failedEmails.emptyTitle")}
              </EmptyTitle>
              <EmptyDescription>
                {t("godEmail.failedEmails.emptyDescription")}
              </EmptyDescription>
            </EmptyHeader>
          </Empty>
        ) : (
          <div className="flex min-w-0 flex-col gap-4">
            <div
              role="region"
              aria-label={t("godEmail.failedEmails.tableLabel")}
              tabIndex={0}
              className="hidden min-w-0 overflow-x-auto focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring md:block [&>[data-slot=table-container]]:overflow-x-visible"
            >
              <Table className="min-w-[1040px] table-fixed">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-24 min-w-24 whitespace-normal">
                      {t("godEmail.failedEmails.columns.kind")}
                    </TableHead>
                    <TableHead className="w-48 min-w-48 whitespace-normal">
                      {t("godEmail.failedEmails.columns.recipient")}
                    </TableHead>
                    <TableHead className="w-16 min-w-16 whitespace-normal">
                      {t("godEmail.failedEmails.columns.attempts")}
                    </TableHead>
                    <TableHead className="whitespace-normal">
                      {t("godEmail.failedEmails.columns.lastError")}
                    </TableHead>
                    <TableHead className="w-36 min-w-36 whitespace-normal">
                      {t("godEmail.failedEmails.columns.status")}
                    </TableHead>
                    <TableHead className="w-32 min-w-32 whitespace-normal">
                      {t("godEmail.failedEmails.columns.nextAttempt")}
                    </TableHead>
                    <TableHead className="w-32 min-w-32 whitespace-normal">
                      {t("godEmail.failedEmails.columns.createdAt")}
                    </TableHead>
                    <TableHead className="w-24 min-w-24 whitespace-normal text-right">
                      {t("godEmail.failedEmails.columns.actions")}
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {items.map((item) => (
                    <FailedEmailRow
                      key={item.id}
                      item={item}
                      pending={retryingIds.has(item.id)}
                      language={i18n.language}
                      onRetry={(target) => void retry(target)}
                    />
                  ))}
                </TableBody>
              </Table>
            </div>
            <div className="flex min-w-0 flex-col gap-3 md:hidden">
              {items.map((item) => (
                <MobileFailedEmailCard
                  key={item.id}
                  item={item}
                  pending={retryingIds.has(item.id)}
                  language={i18n.language}
                  onRetry={(target) => void retry(target)}
                />
              ))}
            </div>
            {emails.hasNextPage && (
              <div className="flex flex-col items-start gap-3">
                <Button
                  variant="outline"
                  disabled={emails.isFetchingNextPage}
                  onClick={() => void emails.fetchNextPage()}
                >
                  {emails.isFetchingNextPage
                    ? t("godEmail.failedEmails.loadingMore")
                    : t("godEmail.failedEmails.loadMore")}
                </Button>
                {emails.isFetchNextPageError && (
                  <ErrorAlert error={emails.error} />
                )}
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  )
}
