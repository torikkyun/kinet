import { useRef, useState, type FormEvent } from "react"
import type { TFunction } from "i18next"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
import type { GodUser, GodUserPatch } from "@/api/endpoints/users"
import { getApiFieldErrors } from "@/api/field-errors"
import { ErrorAlert } from "@/components/error-alert"
import { NotFound } from "@/components/not-found"
import { PageHeader } from "@/components/page-header"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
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
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty"
import {
  Field,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { useMe } from "@/hooks/use-me"

import { useGodUsers, usePatchGodUser } from "./hooks/use-god-users"

type UserAction = "disable" | "enable" | "grant" | "revoke" | "email"

const ACTION_PATCH: Record<Exclude<UserAction, "email">, GodUserPatch> = {
  disable: { disabled: true },
  enable: { disabled: false },
  grant: { is_godmode: true },
  revoke: { is_godmode: false },
}

function actionCopy(action: UserAction, name: string, t: TFunction) {
  switch (action) {
    case "disable":
      return {
        title: t("godUsers.confirm.disableTitle", { name }),
        description: t("godUsers.confirm.disableDescription"),
      }
    case "enable":
      return {
        title: t("godUsers.confirm.enableTitle", { name }),
        description: t("godUsers.confirm.enableDescription"),
      }
    case "grant":
      return {
        title: t("godUsers.confirm.grantTitle", { name }),
        description: t("godUsers.confirm.grantDescription"),
      }
    case "revoke":
      return {
        title: t("godUsers.confirm.revokeTitle", { name }),
        description: t("godUsers.confirm.revokeDescription"),
      }
    case "email":
      return {
        title: t("godUsers.confirm.emailTitle", { name }),
        description: t("godUsers.confirm.emailDescription"),
      }
  }
}

function actionButtonLabel(action: UserAction, t: TFunction) {
  switch (action) {
    case "disable":
      return t("godUsers.disable")
    case "enable":
      return t("godUsers.enable")
    case "grant":
      return t("godUsers.grant")
    case "revoke":
      return t("godUsers.revoke")
    case "email":
      return t("godUsers.changeEmail")
  }
}

function UserCard({
  user,
  currentUserId,
  pending,
  onAction,
}: {
  user: GodUser
  currentUserId: string | undefined
  pending: boolean
  onAction: (user: GodUser, action: UserAction) => void
}) {
  const { t } = useTranslation()
  const isSelf = user.id === currentUserId
  const statusAction: UserAction = user.status === "disabled" ? "enable" : "disable"
  const godmodeAction: UserAction = user.is_godmode ? "revoke" : "grant"
  const disableSelf = isSelf && statusAction === "disable"
  const revokeSelf = isSelf && godmodeAction === "revoke"

  return (
    <article className="min-w-0 rounded-lg border p-4">
      <div className="flex min-w-0 flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="break-words font-medium">{user.name}</h2>
            <Badge variant={user.is_godmode ? "default" : "outline"}>
              {t(user.is_godmode ? "godUsers.godmodeEnabled" : "godUsers.godmodeDisabled")}
            </Badge>
          </div>
          <p className="break-all text-sm text-muted-foreground">{user.email}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <Badge variant={user.status === "disabled" ? "secondary" : "outline"}>
              {t(`audit.userStatuses.${user.status}`)}
            </Badge>
            <Badge variant="secondary">{t(`godUsers.kinds.${user.kind}`)}</Badge>
          </div>
        </div>
        <div className="flex min-w-0 flex-wrap gap-2 sm:justify-end">
          <Button
            variant={statusAction === "disable" ? "outline" : "default"}
            disabled={pending || disableSelf}
            aria-describedby={disableSelf ? "god-user-self-actions-reason" : undefined}
            aria-label={`${actionButtonLabel(statusAction, t)}: ${user.name}`}
            onClick={() => onAction(user, statusAction)}
          >
            {actionButtonLabel(statusAction, t)}
          </Button>
          <Button
            variant={godmodeAction === "revoke" ? "outline" : "default"}
            disabled={pending || revokeSelf}
            aria-describedby={revokeSelf ? "god-user-self-actions-reason" : undefined}
            aria-label={`${actionButtonLabel(godmodeAction, t)}: ${user.name}`}
            onClick={() => onAction(user, godmodeAction)}
          >
            {actionButtonLabel(godmodeAction, t)}
          </Button>
          <Button
            variant="outline"
            disabled={pending}
            aria-label={`${actionButtonLabel("email", t)}: ${user.name}`}
            onClick={() => onAction(user, "email")}
          >
            {actionButtonLabel("email", t)}
          </Button>
        </div>
      </div>
      {isSelf && (
        <p id="god-user-self-actions-reason" className="mt-3 text-xs text-muted-foreground">
          {t("godUsers.selfActionsReason")}
        </p>
      )}
    </article>
  )
}

export function GodUsersPage() {
  const { t } = useTranslation()
  const users = useGodUsers()
  const me = useMe()
  const patchUser = usePatchGodUser()
  const [dialog, setDialog] = useState<{ user: GodUser; action: UserAction } | null>(null)
  const [email, setEmail] = useState("")
  const inFlight = useRef(false)
  const fieldErrors = getApiFieldErrors(patchUser.error)
  const emailTaken = patchUser.error instanceof ApiError && patchUser.error.code === "EMAIL_TAKEN"
  const emailInvalid = fieldErrors.has("email") || emailTaken
  const userItems = users.data?.pages.flatMap((page) => page.items) ?? []

  function openAction(user: GodUser, action: UserAction) {
    patchUser.reset()
    setEmail(action === "email" ? user.email : "")
    setDialog({ user, action })
  }

  function closeDialog() {
    if (patchUser.isPending) return
    patchUser.reset()
    setDialog(null)
  }

  async function confirmAction(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!dialog || inFlight.current) return

    const patch: GodUserPatch =
      dialog.action === "email"
        ? { email: email.trim() }
        : ACTION_PATCH[dialog.action]

    inFlight.current = true
    patchUser.reset()
    try {
      await patchUser.mutateAsync({ userId: dialog.user.id, patch })
      setDialog(null)
    } catch {
      // The mutation error is rendered in this dialog.
    } finally {
      inFlight.current = false
    }
  }

  if (!users.data) {
    if (users.isError) {
      if (users.error instanceof ApiError && users.error.status === 404) {
        return <NotFound />
      }
      return (
        <div className="flex flex-col items-start gap-3">
          <ErrorAlert error={users.error} />
          <Button variant="outline" onClick={() => void users.refetch()}>
            {t("common.retry")}
          </Button>
        </div>
      )
    }
    return (
      <div className="flex flex-col gap-3">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-24 w-full" />
      </div>
    )
  }

  const copy = dialog ? actionCopy(dialog.action, dialog.user.name, t) : null
  const emailFieldError = dialog?.action === "email" && emailInvalid
  const showMutationError = patchUser.isError && !emailFieldError
  const actionLabel = dialog ? actionButtonLabel(dialog.action, t) : ""

  return (
    <div className="flex min-w-0 flex-col gap-6">
      <PageHeader title={t("godNav.users")} description={t("godUsers.description")} />
      {userItems.length === 0 ? (
        <Empty>
          <EmptyHeader>
            <EmptyTitle>{t("godUsers.emptyTitle")}</EmptyTitle>
            <EmptyDescription>{t("godUsers.emptyDescription")}</EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <div className="flex min-w-0 flex-col gap-3">
          {userItems.map((user) => (
            <UserCard
              key={user.id}
              user={user}
              currentUserId={me.data?.id}
              pending={patchUser.isPending}
              onAction={openAction}
            />
          ))}
        </div>
      )}
      {users.hasNextPage && (
        <div className="flex flex-col items-start gap-3">
          <Button
            variant="outline"
            disabled={users.isFetchingNextPage}
            onClick={() => void users.fetchNextPage()}
          >
            {users.isFetchingNextPage ? t("godUsers.loadingMore") : t("godUsers.loadMore")}
          </Button>
          {users.isFetchNextPageError && <ErrorAlert error={users.error} />}
        </div>
      )}
      <AlertDialog
        open={dialog !== null}
        onOpenChange={(open) => {
          if (!open) closeDialog()
        }}
      >
        <AlertDialogContent>
          {dialog && copy && (
            <form onSubmit={confirmAction}>
              <AlertDialogHeader>
                <AlertDialogTitle>
                  {copy.title}
                </AlertDialogTitle>
                <AlertDialogDescription>
                  {copy.description}
                </AlertDialogDescription>
              </AlertDialogHeader>
              {dialog.action === "email" && (
                <FieldGroup className="my-4">
                  <Field data-invalid={emailInvalid || undefined}>
                    <FieldLabel htmlFor="god-user-email">{t("godUsers.email")}</FieldLabel>
                    <Input
                      id="god-user-email"
                      name="email"
                      type="email"
                      autoComplete="email"
                      maxLength={320}
                      value={email}
                      aria-invalid={emailInvalid || undefined}
                      onChange={(event) => {
                        setEmail(event.target.value)
                        patchUser.reset()
                      }}
                      required
                    />
                    {emailFieldError && (
                      <FieldError>
                        {t(emailTaken ? "errors.EMAIL_TAKEN" : "errors.VALIDATION_FAILED")}
                      </FieldError>
                    )}
                  </Field>
                </FieldGroup>
              )}
              {showMutationError && <ErrorAlert error={patchUser.error} />}
              <AlertDialogFooter className="mt-4">
                <AlertDialogCancel disabled={patchUser.isPending} onClick={closeDialog}>
                  {t("godUsers.cancel")}
                </AlertDialogCancel>
                <AlertDialogAction
                  type="submit"
                  variant={dialog.action === "disable" || dialog.action === "revoke" ? "destructive" : "default"}
                  disabled={patchUser.isPending}
                >
                  {patchUser.isPending ? t("godUsers.saving") : actionLabel}
                </AlertDialogAction>
              </AlertDialogFooter>
            </form>
          )}
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
