import { useEffect, useRef, useState, type FormEvent } from "react"
import { EllipsisIcon } from "lucide-react"
import type { TFunction } from "i18next"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
import type { GodUser, GodUserPatch } from "@/api/endpoints/users"
import { getApiFieldErrors } from "@/api/field-errors"
import { ErrorAlert } from "@/components/error-alert"
import { NotFound } from "@/components/not-found"
import { PageHeader } from "@/components/page-header"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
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

function UserIdentity({
  user,
  reasonId,
}: {
  user: GodUser
  reasonId: string | undefined
}) {
  const { t } = useTranslation()

  return (
    <div className="grid min-w-0">
      <span className="break-words font-medium">{user.name}</span>
      <span className="break-all text-sm text-muted-foreground">{user.email}</span>
      {reasonId && (
        <span id={reasonId} className="mt-1 text-xs text-muted-foreground">
          {t("godUsers.selfActionsReason")}
        </span>
      )}
    </div>
  )
}

function UserStatusBadge({ user }: { user: GodUser }) {
  const { t } = useTranslation()

  return (
    <Badge variant={user.status === "disabled" ? "secondary" : "outline"}>
      {t(`audit.userStatuses.${user.status}`)}
    </Badge>
  )
}

function UserKindBadge({ user }: { user: GodUser }) {
  const { t } = useTranslation()

  return <Badge variant="secondary">{t(`godUsers.kinds.${user.kind}`)}</Badge>
}

function UserGodmodeBadge({ user }: { user: GodUser }) {
  const { t } = useTranslation()

  return user.is_godmode ? <Badge>{t("godUsers.godmodeEnabled")}</Badge> : null
}

function UserActions({
  user,
  currentUserId,
  pending,
  reasonId,
  onAction,
  onMenuOpen,
}: {
  user: GodUser
  currentUserId: string | undefined
  pending: boolean
  reasonId: string | undefined
  onAction: (user: GodUser, action: UserAction) => void
  onMenuOpen: (trigger: HTMLButtonElement) => void
}) {
  const { t } = useTranslation()
  const triggerRef = useRef<HTMLButtonElement>(null)
  const isSelf = user.id === currentUserId
  const statusAction: UserAction = user.status === "disabled" ? "enable" : "disable"
  const godmodeAction: UserAction = user.is_godmode ? "revoke" : "grant"
  const disableSelf = isSelf && statusAction === "disable"
  const revokeSelf = isSelf && godmodeAction === "revoke"

  return (
    <DropdownMenu
      onOpenChange={(open) => {
        if (open && triggerRef.current) onMenuOpen(triggerRef.current)
      }}
    >
      <DropdownMenuTrigger
        render={
          <Button
            ref={triggerRef}
            type="button"
            variant="ghost"
            size="icon-sm"
            aria-label={t("godUsers.actionsFor", { name: user.name })}
            disabled={pending}
          />
        }
      >
        <EllipsisIcon />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuGroup>
          <DropdownMenuItem
            disabled={pending}
            onClick={() => onAction(user, "email")}
          >
            {actionButtonLabel("email", t)}
          </DropdownMenuItem>
          <DropdownMenuItem
            disabled={pending || disableSelf}
            aria-describedby={disableSelf ? reasonId : undefined}
            onClick={() => onAction(user, statusAction)}
          >
            {actionButtonLabel(statusAction, t)}
          </DropdownMenuItem>
          <DropdownMenuItem
            disabled={pending || revokeSelf}
            aria-describedby={revokeSelf ? reasonId : undefined}
            onClick={() => onAction(user, godmodeAction)}
          >
            {actionButtonLabel(godmodeAction, t)}
          </DropdownMenuItem>
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

function UserRow({
  user,
  currentUserId,
  pending,
  onAction,
  onMenuOpen,
}: {
  user: GodUser
  currentUserId: string | undefined
  pending: boolean
  onAction: (user: GodUser, action: UserAction) => void
  onMenuOpen: (trigger: HTMLButtonElement) => void
}) {
  const reasonId =
    user.id === currentUserId ? `god-user-self-actions-reason-${user.id}-table` : undefined

  return (
    <TableRow>
      <TableCell className="w-72 min-w-64 max-w-72 whitespace-normal">
        <UserIdentity user={user} reasonId={reasonId} />
      </TableCell>
      <TableCell className="w-36 min-w-36 whitespace-normal">
        <UserStatusBadge user={user} />
      </TableCell>
      <TableCell className="w-28 min-w-28 whitespace-normal">
        <UserKindBadge user={user} />
      </TableCell>
      <TableCell className="w-28 min-w-28 whitespace-normal">
        <UserGodmodeBadge user={user} />
      </TableCell>
      <TableCell className="w-12 min-w-12 text-right">
        <UserActions
          user={user}
          currentUserId={currentUserId}
          pending={pending}
          reasonId={reasonId}
          onAction={onAction}
          onMenuOpen={onMenuOpen}
        />
      </TableCell>
    </TableRow>
  )
}

function MobileUserCard({
  user,
  currentUserId,
  pending,
  onAction,
  onMenuOpen,
}: {
  user: GodUser
  currentUserId: string | undefined
  pending: boolean
  onAction: (user: GodUser, action: UserAction) => void
  onMenuOpen: (trigger: HTMLButtonElement) => void
}) {
  const reasonId =
    user.id === currentUserId ? `god-user-self-actions-reason-${user.id}-mobile` : undefined

  return (
    <article className="flex min-w-0 items-start justify-between gap-3 rounded-lg border p-4">
      <div className="grid min-w-0 gap-2">
        <UserIdentity user={user} reasonId={reasonId} />
        <div className="flex flex-wrap gap-2">
          <UserStatusBadge user={user} />
          <UserKindBadge user={user} />
          <UserGodmodeBadge user={user} />
        </div>
      </div>
      <UserActions
        user={user}
        currentUserId={currentUserId}
        pending={pending}
        reasonId={reasonId}
        onAction={onAction}
        onMenuOpen={onMenuOpen}
      />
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
  const menuTriggerRef = useRef<HTMLButtonElement | null>(null)
  const dialogWasOpen = useRef(false)
  const fieldErrors = getApiFieldErrors(patchUser.error)
  const emailTaken = patchUser.error instanceof ApiError && patchUser.error.code === "EMAIL_TAKEN"
  const emailInvalid = fieldErrors.has("email") || emailTaken
  const userItems = users.data?.pages.flatMap((page) => page.items) ?? []

  useEffect(() => {
    if (dialogWasOpen.current && dialog === null) {
      menuTriggerRef.current?.focus()
    }
    dialogWasOpen.current = dialog !== null
  }, [dialog])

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
      const updated = await patchUser.mutateAsync({ userId: dialog.user.id, patch })
      if (dialog.action === "enable" && updated.status === "invited") {
        toast.success(t("godUsers.toast.enabledInvited", { name: dialog.user.name }))
      } else {
        toast.success(t(`godUsers.toast.${dialog.action}`, { name: dialog.user.name }))
      }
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
        <>
          <div
            role="region"
            aria-label={t("godUsers.tableLabel")}
            tabIndex={0}
            className="hidden min-w-0 overflow-x-auto focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring md:block [&>[data-slot=table-container]]:overflow-x-visible"
          >
            <Table className="min-w-[704px] table-fixed">
              <TableHeader>
                <TableRow>
                  <TableHead className="w-72 min-w-64 max-w-72 whitespace-normal">
                    {t("godUsers.account")}
                  </TableHead>
                  <TableHead className="w-36 min-w-36 whitespace-normal">
                    {t("godUsers.status")}
                  </TableHead>
                  <TableHead className="w-28 min-w-28 whitespace-normal">
                    {t("godUsers.kind")}
                  </TableHead>
                  <TableHead className="w-28 min-w-28 whitespace-normal">
                    {t("godUsers.godmodeColumn")}
                  </TableHead>
                  <TableHead className="w-12 min-w-12">
                    <span className="sr-only">{t("godUsers.actions")}</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {userItems.map((user) => (
                  <UserRow
                    key={user.id}
                    user={user}
                    currentUserId={me.data?.id}
                    pending={patchUser.isPending}
                    onAction={openAction}
                    onMenuOpen={(trigger) => {
                      menuTriggerRef.current = trigger
                    }}
                  />
                ))}
              </TableBody>
            </Table>
          </div>
          <div className="flex min-w-0 flex-col gap-3 md:hidden">
            {userItems.map((user) => (
              <MobileUserCard
                key={user.id}
                user={user}
                currentUserId={me.data?.id}
                pending={patchUser.isPending}
                onAction={openAction}
                onMenuOpen={(trigger) => {
                  menuTriggerRef.current = trigger
                }}
              />
            ))}
          </div>
        </>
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
                      aria-describedby={emailInvalid ? "god-user-email-error" : undefined}
                      onChange={(event) => {
                        setEmail(event.target.value)
                        patchUser.reset()
                      }}
                      required
                    />
                    {emailFieldError && (
                      <FieldError id="god-user-email-error">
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
