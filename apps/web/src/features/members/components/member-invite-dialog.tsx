import { useRef, useState, type FormEvent } from "react"
import { Link } from "@tanstack/react-router"
import { SendIcon, XIcon } from "lucide-react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
import type { MemberInviteInput } from "@/api/endpoints/members"
import type { AssignableRole, Project } from "@/api/endpoints/projects"
import { getApiFieldErrors } from "@/api/field-errors"
import { ErrorAlert } from "@/components/error-alert"
import { RoleSelect } from "@/components/role-select"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  DialogClose,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
  FieldLegend,
  FieldSet,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { useAssignableRoles } from "@/hooks/use-projects"
import { useMe } from "@/hooks/use-me"

import { useInviteMember } from "../hooks/use-members"

function InviteProjectRole({
  workspaceSlug,
  project,
  value,
  inheritLabel,
  disabled,
  describedBy,
  onChange,
}: {
  workspaceSlug: string
  project: Project
  value: string | null
  inheritLabel: string
  disabled: boolean
  describedBy?: string
  onChange: (value: string | null) => void
}) {
  const { t } = useTranslation()
  const roles = useAssignableRoles(workspaceSlug, project.key, project.can.update_members)

  return (
    <Field orientation="responsive" className="min-w-0">
      <FieldLabel htmlFor={`invite-project-${project.key}`} className="min-w-0">
        <span className="flex min-w-0 gap-2">
          <span className="font-medium">{project.key}</span>
          <span className="truncate font-normal text-muted-foreground">{project.name}</span>
        </span>
      </FieldLabel>
      {roles.isLoading ? (
        <Skeleton className="h-10 w-full sm:min-w-64" />
      ) : (
        <RoleSelect
          id={`invite-project-${project.key}`}
          roles={roles.data?.items ?? []}
          value={value}
          nullLabel={inheritLabel}
          onValueChange={onChange}
          disabled={disabled || roles.isError || roles.isFetching}
          ariaDescribedBy={describedBy}
        />
      )}
      {roles.isError && (
        <div className="flex flex-col gap-2 sm:col-span-2">
          <ErrorAlert error={roles.error} />
          <Button type="button" variant="outline" onClick={() => void roles.refetch()}>
            {t("common.retry")}
          </Button>
        </div>
      )}
    </Field>
  )
}

export function MemberInviteDialog({
  workspaceSlug,
  workspaceName,
  projects,
  roles,
  rolesLoading,
  rolesError,
  onRetryRoles,
  onClose,
}: {
  workspaceSlug: string
  workspaceName: string
  projects: Project[]
  roles: AssignableRole[]
  rolesLoading: boolean
  rolesError: unknown
  onRetryRoles: () => void
  onClose: () => void
}) {
  const { t, i18n } = useTranslation()
  const me = useMe()
  const invite = useInviteMember(workspaceSlug)
  const submitting = useRef(false)
  const [email, setEmail] = useState("")
  const [name, setName] = useState("")
  const [locale, setLocale] = useState<"vi" | "en">(
    i18n.language.startsWith("en") ? "en" : "vi",
  )
  const [roleId, setRoleId] = useState<string | null>(null)
  const [overrides, setOverrides] = useState<Record<string, string>>({})
  const fieldErrors = getApiFieldErrors(invite.error)
  const invalidFields = ["email", "name", "role_id"]
  const hasOverrideFieldError = [...fieldErrors].some(
    (field) => field === "overrides" || field.startsWith("overrides."),
  )
  const alreadyMember = invite.error instanceof ApiError && invite.error.code === "ALREADY_MEMBER"
  const emailErrorIds =
    [
      fieldErrors.has("email") && "member-invite-email-error",
      alreadyMember && "member-invite-already-member-error",
    ]
      .filter(Boolean)
      .join(" ") || undefined
  const hasVisibleFieldErrors =
    alreadyMember || hasOverrideFieldError || invalidFields.some((field) => fieldErrors.has(field))
  const workspaceRole = roles.find((role) => role.id === roleId)
  const editableProjects = projects.filter((project) => project.can.update_members)
  const inheritLabel = workspaceRole
    ? t("members.inheritRole", { role: workspaceRole.name })
    : t("members.inheritWorkspace")
  const notImplemented =
    invite.error instanceof ApiError && invite.error.code === "NOT_IMPLEMENTED"
  const smtpNotConfigured =
    invite.error instanceof ApiError && invite.error.code === "SMTP_NOT_CONFIGURED"

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting.current || invite.isPending) return
    submitting.current = true

    const input: MemberInviteInput = {
      email: email.trim(),
      name: name.trim() || null,
      locale,
      role_id: roleId,
      overrides: Object.entries(overrides).map(([projectKey, projectRoleId]) => ({
        project_key: projectKey,
        role_id: projectRoleId,
      })),
    }

    try {
      const invited = await invite.mutateAsync(input)
      toast.success(t("members.toast.invited", { name: invited.name || invited.email }))
      onClose()
    } catch {
      // Keep the draft visible when the API rejects the invitation.
    } finally {
      submitting.current = false
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !invite.isPending) onClose()
      }}
    >
      <DialogContent
        className="flex max-h-[90svh] flex-col overflow-hidden sm:max-w-lg"
        showCloseButton={false}
      >
        <DialogClose
          render={
            <Button
              size="icon-sm"
              variant="ghost"
              className="absolute top-2 right-2"
              aria-label={t("common.close")}
            />
          }
        >
          <XIcon />
        </DialogClose>
        <form onSubmit={submit} className="contents" noValidate>
          <div className="-mx-1 flex min-h-0 flex-col gap-4 overflow-y-auto px-1">
            <DialogHeader>
              <DialogTitle>{t("members.inviteTitle", { workspace: workspaceName })}</DialogTitle>
              <DialogDescription>{t("members.inviteDescription")}</DialogDescription>
            </DialogHeader>
            {smtpNotConfigured && (
              <Alert variant="destructive">
                <AlertTitle>{t("members.smtpTitle")}</AlertTitle>
                <AlertDescription>
                  {me.data?.is_godmode ? (
                    <Link to="/god/email" className="underline underline-offset-4">
                      {t("members.smtpGodmodeHint")}
                    </Link>
                  ) : (
                    t("members.smtpMemberHint")
                  )}
                </AlertDescription>
              </Alert>
            )}
            <FieldGroup>
              <Field data-invalid={fieldErrors.has("email") || undefined}>
                <FieldLabel htmlFor="member-invite-email">{t("members.email")}</FieldLabel>
                <Input
                  id="member-invite-email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  value={email}
                  aria-invalid={fieldErrors.has("email") || undefined}
                  aria-describedby={emailErrorIds}
                  onChange={(event) => {
                    setEmail(event.target.value)
                    invite.reset()
                  }}
                  required
                />
                {fieldErrors.has("email") && (
                  <FieldError id="member-invite-email-error">{t("errors.VALIDATION_FAILED")}</FieldError>
                )}
                {alreadyMember && (
                  <FieldError id="member-invite-already-member-error">{t("errors.ALREADY_MEMBER")}</FieldError>
                )}
              </Field>
              <Field data-invalid={fieldErrors.has("name") || undefined}>
                <FieldLabel htmlFor="member-invite-name">{t("members.name")}</FieldLabel>
                <Input
                  id="member-invite-name"
                  name="name"
                  value={name}
                  maxLength={200}
                  aria-invalid={fieldErrors.has("name") || undefined}
                  aria-describedby={fieldErrors.has("name") ? "member-invite-name-error" : undefined}
                  onChange={(event) => {
                    setName(event.target.value)
                    invite.reset()
                  }}
                />
                <FieldDescription>{t("members.nameHint")}</FieldDescription>
                {fieldErrors.has("name") && (
                  <FieldError id="member-invite-name-error">{t("errors.VALIDATION_FAILED")}</FieldError>
                )}
              </Field>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field data-invalid={fieldErrors.has("role_id") || undefined}>
                  <FieldLabel htmlFor="member-invite-role">{t("members.workspaceRole")}</FieldLabel>
                  {rolesLoading ? (
                    <Skeleton className="h-10 w-full" />
                  ) : (
                    <RoleSelect
                      id="member-invite-role"
                      roles={roles}
                      value={roleId}
                      nullLabel={t("members.noRole")}
                      onValueChange={(value) => {
                        setRoleId(value)
                        invite.reset()
                      }}
                      disabled={invite.isPending || !!rolesError}
                      ariaInvalid={fieldErrors.has("role_id")}
                      ariaDescribedBy={fieldErrors.has("role_id") ? "member-invite-role-error" : undefined}
                    />
                  )}
                  <FieldDescription>{t("members.assignableRolesHint")}</FieldDescription>
                  {fieldErrors.has("role_id") && (
                    <FieldError id="member-invite-role-error">{t("errors.VALIDATION_FAILED")}</FieldError>
                  )}
                </Field>
                <Field>
                  <FieldLabel htmlFor="member-invite-locale">{t("members.emailLocale")}</FieldLabel>
                  <Select
                    items={[
                      { value: "vi", label: t("language.vi") },
                      { value: "en", label: t("language.en") },
                    ]}
                    value={locale}
                    onValueChange={(value) => {
                      if (value === "vi" || value === "en") setLocale(value)
                      invite.reset()
                    }}
                  >
                    <SelectTrigger id="member-invite-locale">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectGroup>
                        <SelectItem value="vi">{t("language.vi")}</SelectItem>
                        <SelectItem value="en">{t("language.en")}</SelectItem>
                      </SelectGroup>
                    </SelectContent>
                  </Select>
                </Field>
              </div>
              {rolesError != null && (
                <div className="flex flex-col gap-2">
                  <ErrorAlert error={rolesError} />
                  <Button type="button" variant="outline" onClick={onRetryRoles}>
                    {t("common.retry")}
                  </Button>
                </div>
              )}
              {(editableProjects.length > 0 || hasOverrideFieldError) && (
                <FieldSet className="min-w-0">
                  <FieldLegend variant="label">{t("members.projectOverrides")}</FieldLegend>
                  {editableProjects.map((project) => (
                    <InviteProjectRole
                      key={project.key}
                      workspaceSlug={workspaceSlug}
                      project={project}
                      value={overrides[project.key] ?? null}
                      inheritLabel={inheritLabel}
                      disabled={invite.isPending}
                      describedBy={hasOverrideFieldError ? "member-invite-overrides-error" : undefined}
                      onChange={(value) => {
                        setOverrides((current) => {
                          if (value === null) {
                            const next = { ...current }
                            delete next[project.key]
                            return next
                          }
                          return { ...current, [project.key]: value }
                        })
                        invite.reset()
                      }}
                    />
                  ))}
                  {hasOverrideFieldError && (
                    <FieldError id="member-invite-overrides-error">{t("errors.VALIDATION_FAILED")}</FieldError>
                  )}
                </FieldSet>
              )}
              {invite.isError && !hasVisibleFieldErrors && !smtpNotConfigured && (
                <ErrorAlert
                  error={invite.error}
                  hint={notImplemented ? t("members.inviteNotImplemented") : undefined}
                />
              )}
            </FieldGroup>
          </div>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={onClose}
              disabled={invite.isPending}
            >
              {t("projects.cancel")}
            </Button>
            <Button
              type="submit"
              disabled={invite.isPending || !email.trim() || rolesLoading || !!rolesError}
            >
              <SendIcon data-icon="inline-start" />
              {invite.isPending ? t("members.inviting") : t("members.invite")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
