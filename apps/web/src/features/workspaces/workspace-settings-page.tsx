import { useEffect, useRef, useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
import { apiErrorMessage } from "@/api/error-message"
import { getApiFieldErrors } from "@/api/field-errors"
import { ErrorAlert } from "@/components/error-alert"
import { NotFound } from "@/components/not-found"
import { PageHeader } from "@/components/page-header"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { useCurrentWorkspace } from "@/hooks/use-current-workspace"

import { ArchiveCard } from "./components/archive-card"
import {
  useArchiveWorkspace,
  useUnarchiveWorkspace,
  useUpdateWorkspace,
} from "./hooks/use-workspace-admin"

export function WorkspaceSettingsPage({ workspaceSlug }: { workspaceSlug: string }) {
  const { t } = useTranslation()
  const { workspace, workspaces } = useCurrentWorkspace()
  const currentWorkspace = workspace?.slug === workspaceSlug ? workspace : undefined
  const updateWorkspace = useUpdateWorkspace(workspaceSlug)
  const archiveWorkspace = useArchiveWorkspace(workspaceSlug)
  const unarchiveWorkspace = useUnarchiveWorkspace(workspaceSlug)
  const [name, setName] = useState(currentWorkspace?.name ?? "")
  const baselineName = useRef(currentWorkspace?.name)
  const previousUpdatedAt = useRef(currentWorkspace?.updated_at)
  const inFlight = useRef(false)

  useEffect(() => {
    if (!currentWorkspace || previousUpdatedAt.current === currentWorkspace.updated_at) return
    previousUpdatedAt.current = currentWorkspace.updated_at

    if (baselineName.current !== undefined && name.trim() !== baselineName.current) return

    baselineName.current = currentWorkspace.name
    setName(currentWorkspace.name)
  }, [currentWorkspace, name])

  if (!workspaces.data) {
    if (workspaces.isError) {
      if (workspaces.error instanceof ApiError && workspaces.error.status === 404) {
        return <NotFound />
      }
      return (
        <div className="flex flex-col items-start gap-3">
          <ErrorAlert error={workspaces.error} />
          <Button variant="outline" onClick={() => void workspaces.refetch()}>
            {t("common.retry")}
          </Button>
        </div>
      )
    }
    return <Skeleton className="h-64 w-full" />
  }
  if (!currentWorkspace?.can.read) return <NotFound />
  if (updateWorkspace.error instanceof ApiError && updateWorkspace.error.status === 404) {
    return <NotFound />
  }

  const fieldErrors = getApiFieldErrors(updateWorkspace.error)
  const hasChanges = name.trim() !== currentWorkspace.name
  const canUpdate = currentWorkspace.can.update
  const canArchive = currentWorkspace.can.archive
  const archived = Boolean(currentWorkspace.archived_at)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!hasChanges || !canUpdate || inFlight.current) return

    inFlight.current = true
    updateWorkspace.reset()
    try {
      const updated = await updateWorkspace.mutateAsync({ name: name.trim() })
      baselineName.current = updated.name
      previousUpdatedAt.current = updated.updated_at
      setName(updated.name)
      toast.success(t("workspaceSettings.saved"))
    } catch {
      // The mutation error stays visible beside the field or in the form.
    } finally {
      inFlight.current = false
    }
  }

  async function archive() {
    archiveWorkspace.reset()
    try {
      const updated = await archiveWorkspace.mutateAsync()
      baselineName.current = updated.name
      previousUpdatedAt.current = updated.updated_at
      setName(updated.name)
      updateWorkspace.reset()
      toast.success(t("archive.workspaceArchivedToast", { name: updated.name }))
      return true
    } catch (error) {
      if (!(error instanceof ApiError && error.code === "ARCHIVED")) return false
      // Someone else archived it first: drop the draft the user agreed to discard, then resync.
      previousUpdatedAt.current = undefined
      updateWorkspace.reset()
      setName(baselineName.current ?? "")
      toast.error(apiErrorMessage(error, t))
      return true
    }
  }

  async function unarchive() {
    unarchiveWorkspace.reset()
    try {
      const updated = await unarchiveWorkspace.mutateAsync()
      baselineName.current = updated.name
      previousUpdatedAt.current = updated.updated_at
      setName(updated.name)
      updateWorkspace.reset()
      toast.success(t("archive.workspaceUnarchivedToast", { name: updated.name }))
    } catch {
      // The mutation error stays visible in the archive card.
    }
  }

  const headerDescription =
    !canUpdate && !archived
      ? t("workspaceSettings.readOnlyDescription")
      : t("workspaceSettings.description")

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t("workspaceSettings.title")}
        description={headerDescription}
      />
      <Card>
        <CardHeader>
          <CardTitle>{t("workspaceSettings.general")}</CardTitle>
          <CardDescription>{t("workspaceSettings.generalDescription")}</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={submit}>
            <FieldGroup>
              <Field data-invalid={fieldErrors.has("name") || undefined}>
                <FieldLabel htmlFor="workspace-settings-name">
                  {t("workspaceSettings.name")}
                </FieldLabel>
                <Input
                  id="workspace-settings-name"
                  name="name"
                  value={name}
                  maxLength={120}
                  pattern=".*\S.*"
                  aria-invalid={fieldErrors.has("name") || undefined}
                  aria-describedby={fieldErrors.has("name") ? "workspace-settings-name-error" : undefined}
                  onChange={(event) => {
                    setName(event.target.value)
                    updateWorkspace.reset()
                  }}
                  disabled={!canUpdate}
                  required
                />
                {fieldErrors.has("name") && (
                  <FieldError id="workspace-settings-name-error">{t("errors.VALIDATION_FAILED")}</FieldError>
                )}
              </Field>
              <Field>
                <FieldLabel htmlFor="workspace-settings-slug">
                  {t("workspaceSettings.slug")}
                </FieldLabel>
                <Input
                  id="workspace-settings-slug"
                  name="slug"
                  value={currentWorkspace.slug}
                  readOnly
                  aria-readonly="true"
                />
                <FieldDescription>{t("workspaceSettings.slugDescription")}</FieldDescription>
              </Field>
              {updateWorkspace.isError && !fieldErrors.has("name") && (
                <ErrorAlert error={updateWorkspace.error} />
              )}
              {canUpdate && (
                <div className="flex flex-wrap gap-2">
                  <Button type="submit" disabled={!hasChanges || updateWorkspace.isPending}>
                    {updateWorkspace.isPending
                      ? t("workspaceSettings.saving")
                      : t("workspaceSettings.save")}
                  </Button>
                </div>
              )}
            </FieldGroup>
          </form>
        </CardContent>
      </Card>
      {canArchive && (
        <ArchiveCard
          title={t("archive.workspaceCardTitle")}
          description={t("archive.workspaceCardDescription")}
          archived={archived}
          archivePending={archiveWorkspace.isPending}
          unarchivePending={unarchiveWorkspace.isPending}
          archiveError={archiveWorkspace.error}
          unarchiveError={unarchiveWorkspace.error}
          onArchive={archive}
          onUnarchive={unarchive}
          onOpenArchive={() => archiveWorkspace.reset()}
          confirmTitle={t("archive.confirmWorkspaceTitle", { name: currentWorkspace.name })}
          confirmDescription={t("archive.confirmWorkspaceDescription")}
          hasUnsavedChanges={hasChanges}
        />
      )}
    </div>
  )
}
