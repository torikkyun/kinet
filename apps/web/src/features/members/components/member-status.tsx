import { Link } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
import type { WorkspaceMember } from "@/api/endpoints/members"
import { ErrorAlert } from "@/components/error-alert"
import { statusVariants } from "@/components/member-status-variants"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"

export function formatLocalDate(value: string | null | undefined): string | null {
  if (!value) return null
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return null
  return [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, "0"),
    String(date.getDate()).padStart(2, "0"),
  ].join("-")
}

export function MemberStatus({ member }: { member: WorkspaceMember }) {
  const { t } = useTranslation()

  return (
    <div className="flex flex-col items-start gap-1">
      {member.status === "active" ? (
        <span>{t("members.status.active")}</span>
      ) : (
        <Badge variant={statusVariants[member.status]}>{t(`members.status.${member.status}`)}</Badge>
      )}
      {member.status === "invited" && member.invite && member.invite.status !== "sent" && (
        <Badge variant={member.invite.status === "failed" ? "destructive" : "outline"}>
          {t(`members.inviteStatus.${member.invite.status}`)}
        </Badge>
      )}
      {member.status === "invited" && !member.invite && member.can.resend_invite && (
        <Badge variant="outline">{t("members.inviteStatus.needsResend")}</Badge>
      )}
    </div>
  )
}

export function MemberEmailStatus({
  member,
  showResend = false,
  isPending = false,
  isGodmode = false,
  error,
  onResend,
}: {
  member: WorkspaceMember
  showResend?: boolean
  isPending?: boolean
  isGodmode?: boolean
  error?: unknown
  onResend?: () => void
}) {
  const { t } = useTranslation()
  if (member.status !== "invited" || (!member.invite && !member.can.resend_invite)) return null

  const sentAt = formatLocalDate(member.invite?.sent_at)
  const expiresAt = formatLocalDate(member.invite?.expires_at)
  const canResend = member.can.resend_invite
  const canResendNow = canResend && member.invite?.status !== "sending"
  const smtpNotConfigured = error instanceof ApiError && error.code === "SMTP_NOT_CONFIGURED"
  // Resend cooldown is not fixed in email settings, so it gets no link.
  const resendTooSoon = error instanceof ApiError && error.code === "RESEND_TOO_SOON"
  const showGodmodeEmailLink =
    isGodmode && !resendTooSoon && (member.invite?.status === "failed" || smtpNotConfigured)

  return (
    <div className="flex flex-col items-start gap-1">
      {member.invite?.status === "sent" && (sentAt || expiresAt) && (
        <span className="text-xs text-muted-foreground">
          {t("members.inviteDates", { sentAt, expiresAt })}
        </span>
      )}
      {showResend && canResend && (
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={!canResendNow || isPending}
          onClick={(event) => {
            event.stopPropagation()
            onResend?.()
          }}
        >
          {member.invite ? t("members.resendInvite") : t("members.sendInvite")}
        </Button>
      )}
      {error != null && <ErrorAlert error={error} />}
      {showGodmodeEmailLink && (
        <Button
          size="sm"
          variant="link"
          nativeButton={false}
          render={<Link to="/god/email" />}
        >
          {t("members.smtpGodmodeLink")}
        </Button>
      )}
    </div>
  )
}
