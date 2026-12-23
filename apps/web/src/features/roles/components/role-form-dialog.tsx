import { useState } from "react"
import type { FormEvent } from "react"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
import { getApiFieldErrors } from "@/api/field-errors"
import type { WorkspaceRole } from "@/api/endpoints/roles"
import { ErrorAlert } from "@/components/error-alert"
import {
  Dialog,
  DialogClose,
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
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Button } from "@/components/ui/button"

export type RoleFormMode = "create" | "rename" | "clone"
export type RoleFormValues = { name: string; description: string | null }

export function RoleFormDialog({
  mode,
  role,
  pending,
  error,
  onClose,
  onErrorReset,
  onSubmit,
}: {
  mode: RoleFormMode
  role?: WorkspaceRole
  pending: boolean
  error: unknown
  onClose: () => void
  onErrorReset: () => void
  onSubmit: (values: RoleFormValues) => Promise<void>
}) {
  const { t } = useTranslation()
  const [name, setName] = useState(() => {
    if (mode === "create") return ""
    if (mode === "clone")
      return `${role?.name ?? ""}${t("roles.cloneNameSuffix")}`
    return role?.name ?? ""
  })
  const [description, setDescription] = useState(
    mode === "create" ? "" : (role?.description ?? ""),
  )
  const [submitting, setSubmitting] = useState(false)
  const [emptyNameError, setEmptyNameError] = useState(false)
  const fieldErrors = getApiFieldErrors(error)
  const hasFieldError = (field: string) =>
    [...fieldErrors].some(
      (path) => path === field || path.startsWith(`${field}.`),
    )
  const nameTaken =
    error instanceof ApiError && error.code === "ROLE_NAME_TAKEN"
  const nameError = emptyNameError || nameTaken || hasFieldError("name")
  const descriptionError = hasFieldError("description")
  const hasValidationFieldError = nameError || descriptionError
  const nameErrorIds =
    [
      emptyNameError && "role-name-required-error",
      nameTaken && "role-name-taken-error",
      !emptyNameError && !nameTaken && hasFieldError("name") && "role-name-validation-error",
    ]
      .filter(Boolean)
      .join(" ") || undefined
  const titles: Record<RoleFormMode, string> = {
    create: t("roles.createTitle"),
    rename: t("roles.renameTitle"),
    clone: t("roles.cloneTitle"),
  }
  const notes: Record<RoleFormMode, string> = {
    create: t("roles.createNote"),
    rename: t("roles.renameNote"),
    clone: t("roles.cloneNote"),
  }
  const submitLabels: Record<RoleFormMode, string> = {
    create: t("roles.create"),
    rename: t("roles.save"),
    clone: t("roles.clone"),
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting || pending) return
    const cleanName = name.trim()
    if (!cleanName) {
      setEmptyNameError(true)
      return
    }

    setEmptyNameError(false)
    setSubmitting(true)
    try {
      await onSubmit({
        name: cleanName,
        description: description.trim() || null,
      })
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !pending && !submitting) onClose()
      }}
    >
      <DialogContent showCloseButton={false}>
        <form onSubmit={submit} className="contents" noValidate>
          <DialogHeader>
            <DialogTitle>{titles[mode]}</DialogTitle>
            <DialogDescription>{notes[mode]}</DialogDescription>
          </DialogHeader>
          <FieldGroup>
            <Field data-invalid={nameError || undefined}>
              <FieldLabel htmlFor="role-name">{t("roles.name")}</FieldLabel>
              <Input
                id="role-name"
                value={name}
                disabled={pending || submitting}
                aria-invalid={nameError || undefined}
                aria-describedby={nameErrorIds}
                onChange={(event) => {
                  setName(event.target.value)
                  setEmptyNameError(false)
                  onErrorReset()
                }}
              />
              {emptyNameError && (
                <FieldError id="role-name-required-error">{t("roles.nameRequired")}</FieldError>
              )}
              {nameTaken && (
                <FieldError id="role-name-taken-error">{t("errors.ROLE_NAME_TAKEN")}</FieldError>
              )}
              {!emptyNameError && !nameTaken && hasFieldError("name") && (
                <FieldError id="role-name-validation-error">{t("errors.VALIDATION_FAILED")}</FieldError>
              )}
            </Field>
            {mode !== "clone" && (
              <Field data-invalid={descriptionError || undefined}>
                <FieldLabel htmlFor="role-description">
                  {t("roles.descriptionLabel")}
                </FieldLabel>
                <Input
                  id="role-description"
                  maxLength={10000}
                  value={description}
                  disabled={pending || submitting}
                  aria-invalid={descriptionError || undefined}
                  aria-describedby={descriptionError ? "role-description-error" : undefined}
                  onChange={(event) => {
                    setDescription(event.target.value)
                    onErrorReset()
                  }}
                />
                {descriptionError ? (
                  <FieldError id="role-description-error">{t("errors.VALIDATION_FAILED")}</FieldError>
                ) : (
                  <FieldDescription>
                    {t("roles.descriptionHint")}
                  </FieldDescription>
                )}
              </Field>
            )}
          </FieldGroup>
          {error !== null &&
            error !== undefined &&
            !hasValidationFieldError && <ErrorAlert error={error} />}
          <DialogFooter>
            <DialogClose
              render={
                <Button variant="outline" disabled={pending || submitting} />
              }
              onClick={onClose}
            >
              {t("roles.cancel")}
            </DialogClose>
            <Button type="submit" disabled={pending || submitting}>
              {submitLabels[mode]}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
