import { useEffect, useRef, useState, type FormEvent } from "react"
import { ArchiveIcon } from "lucide-react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import {
  Field as SdkField,
  FieldError as SdkFieldError,
  FieldLabel as SdkFieldLabel,
} from "@ui-sdk/react/field"

import { ApiError } from "@/api/client"
import { apiErrorMessage } from "@/api/error-message"
import { getApiFieldErrors } from "@/api/field-errors"
import { DateInput } from "@/components/date-input"
import { ErrorAlert } from "@/components/error-alert"
import { NotFound } from "@/components/not-found"
import { PageHeader } from "@/components/page-header"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Textarea } from "@/components/ui/textarea"
import { useCurrentWorkspace } from "@/hooks/use-current-workspace"
import {
  useArchiveProject,
  useProject,
  useUnarchiveProject,
  useUpdateProject,
} from "@/hooks/use-projects"

import { ArchiveCard } from "./components/archive-card"
import { projectFormValues, projectUpdateFromForm, type ProjectFormValues } from "./project-form"
import { ProjectMembers } from "./project-members"

export function ProjectSettingsPage({
  workspaceSlug,
  projectKey,
}: {
  workspaceSlug: string
  projectKey: string
}) {
  const { t, i18n } = useTranslation()
  const { workspace } = useCurrentWorkspace()
  const projectQuery = useProject(workspaceSlug, projectKey, !!workspace)
  const updateProject = useUpdateProject(workspaceSlug, projectKey)
  const archiveProject = useArchiveProject(workspaceSlug, projectKey)
  const unarchiveProject = useUnarchiveProject(workspaceSlug, projectKey)
  const project = projectQuery.data
  const [values, setValues] = useState<ProjectFormValues | null>(() =>
    project ? projectFormValues(project) : null,
  )
  const baselineProject = useRef(project)
  const previousUpdatedAt = useRef(project?.updated_at)

  useEffect(() => {
    if (!project || previousUpdatedAt.current === project.updated_at) return
    previousUpdatedAt.current = project.updated_at

    if (
      values &&
      baselineProject.current &&
      Object.keys(projectUpdateFromForm(baselineProject.current, values)).length > 0
    ) {
      return
    }

    baselineProject.current = project
    setValues(projectFormValues(project))
  }, [project, values])

  if (!workspace) return <NotFound />
  if (projectQuery.error instanceof ApiError && projectQuery.error.status === 404) {
    return <NotFound />
  }
  if (!project) {
    if (projectQuery.isError) {
      return (
        <div className="flex flex-col gap-3">
          <ErrorAlert error={projectQuery.error} />
          <Button variant="outline" onClick={() => void projectQuery.refetch()}>
            {t("common.retry")}
          </Button>
        </div>
      )
    }
    return <Skeleton className="h-64 w-full" />
  }
  if (!values) return <Skeleton className="h-64 w-full" />

  const canUpdate = project.can.update
  if (updateProject.error instanceof ApiError && updateProject.error.status === 404) {
    return <NotFound />
  }
  const fieldErrors = getApiFieldErrors(updateProject.error)
  const invalidFields = ["name", "description", "start_date", "target_date"]
  const hasVisibleFieldErrors = invalidFields.some((field) => fieldErrors.has(field))
  const changes = projectUpdateFromForm(project, values)
  const hasChanges = Object.keys(changes).length > 0
  const canArchive = project.can.archive
  const archived = Boolean(project.archived_at)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!hasChanges || !canUpdate) return
    updateProject.reset()
    try {
      const updatedProject = await updateProject.mutateAsync(changes)
      baselineProject.current = updatedProject
      setValues(projectFormValues(updatedProject))
    } catch {
      // The mutation error stays visible beside the field or in the form.
    }
  }

  async function archive() {
    archiveProject.reset()
    try {
      const updatedProject = await archiveProject.mutateAsync()
      baselineProject.current = updatedProject
      previousUpdatedAt.current = updatedProject.updated_at
      setValues(projectFormValues(updatedProject))
      updateProject.reset()
      toast.success(t("archive.projectArchivedToast", { name: updatedProject.name }))
      return true
    } catch (error) {
      if (!(error instanceof ApiError && error.code === "ARCHIVED")) return false
      // Someone else archived it first: drop the draft the user agreed to discard, then resync.
      previousUpdatedAt.current = undefined
      updateProject.reset()
      if (baselineProject.current) setValues(projectFormValues(baselineProject.current))
      toast.error(apiErrorMessage(error, t))
      return true
    }
  }

  async function unarchive() {
    unarchiveProject.reset()
    try {
      const updatedProject = await unarchiveProject.mutateAsync()
      baselineProject.current = updatedProject
      previousUpdatedAt.current = updatedProject.updated_at
      setValues(projectFormValues(updatedProject))
      updateProject.reset()
      toast.success(t("archive.projectUnarchivedToast", { name: updatedProject.name }))
    } catch {
      // The mutation error stays visible in the archive card.
    }
  }

  const headerDescription =
    !canUpdate && !archived
      ? t("projectSettings.readOnlyDescription", { key: project.key })
      : t("projectSettings.description", { key: project.key })

  return (
    <div className="flex flex-col gap-6">
      {project.archived_at && (
        <Alert>
          <ArchiveIcon />
          <AlertTitle>{t("archive.projectNoticeTitle")}</AlertTitle>
          <AlertDescription>{t("archive.projectNoticeDescription")}</AlertDescription>
        </Alert>
      )}
      <PageHeader
        title={project.name}
        description={headerDescription}
      />
      <Card>
        <CardHeader>
          <CardTitle>{t("projectSettings.general")}</CardTitle>
          <CardDescription>{t("projectSettings.generalDescription")}</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={submit}>
            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="project-settings-key">{t("projects.key")}</FieldLabel>
                <Input
                  id="project-settings-key"
                  value={project.key}
                  readOnly
                  aria-readonly="true"
                />
              </Field>
              <Field data-invalid={fieldErrors.has("name") || undefined}>
                <FieldLabel htmlFor="project-settings-name">{t("projects.name")}</FieldLabel>
                <Input
                  id="project-settings-name"
                  name="name"
                  value={values.name}
                  maxLength={120}
                  pattern=".*\S.*"
                  aria-invalid={fieldErrors.has("name") || undefined}
                  aria-describedby={fieldErrors.has("name") ? "project-settings-name-error" : undefined}
                  onChange={(event) => {
                    setValues({ ...values, name: event.target.value })
                    updateProject.reset()
                  }}
                  readOnly={!canUpdate}
                  required
                />
                {fieldErrors.has("name") && (
                  <FieldError id="project-settings-name-error">{t("errors.VALIDATION_FAILED")}</FieldError>
                )}
              </Field>
              <Field data-invalid={fieldErrors.has("description") || undefined}>
                <FieldLabel htmlFor="project-settings-description">
                  {t("projectSettings.descriptionLabel")}
                </FieldLabel>
                <Textarea
                  id="project-settings-description"
                  name="description"
                  maxLength={10000}
                  value={values.description}
                  aria-invalid={fieldErrors.has("description") || undefined}
                  aria-describedby={fieldErrors.has("description") ? "project-settings-description-error" : undefined}
                  onChange={(event) => {
                    setValues({ ...values, description: event.target.value })
                    updateProject.reset()
                  }}
                  readOnly={!canUpdate}
                />
                {fieldErrors.has("description") && (
                  <FieldError id="project-settings-description-error">{t("errors.VALIDATION_FAILED")}</FieldError>
                )}
              </Field>
              <div className="grid gap-4 sm:grid-cols-2">
                <SdkField
                  className="flex w-full flex-col gap-2"
                  invalid={fieldErrors.has("start_date") || undefined}
                >
                  <SdkFieldLabel>{t("projects.startDate")}</SdkFieldLabel>
                  <DateInput
                    id="project-settings-start-date"
                    name="start_date"
                    locale={i18n.language.startsWith("en") ? "en-US" : "vi-VN"}
                    value={values.start_date || null}
                    aria-invalid={fieldErrors.has("start_date") || undefined}
                    onValueChange={(start_date) => {
                      setValues({ ...values, start_date: start_date ?? "" })
                      updateProject.reset()
                    }}
                    readOnly={!canUpdate}
                  />
                  {fieldErrors.has("start_date") && (
                    <SdkFieldError id="project-settings-start-date-error" className="text-sm font-normal text-destructive">
                      {t("errors.VALIDATION_FAILED")}
                    </SdkFieldError>
                  )}
                </SdkField>
                <SdkField
                  className="flex w-full flex-col gap-2"
                  invalid={fieldErrors.has("target_date") || undefined}
                >
                  <SdkFieldLabel>{t("projects.targetDate")}</SdkFieldLabel>
                  <DateInput
                    id="project-settings-target-date"
                    name="target_date"
                    locale={i18n.language.startsWith("en") ? "en-US" : "vi-VN"}
                    value={values.target_date || null}
                    aria-invalid={fieldErrors.has("target_date") || undefined}
                    onValueChange={(target_date) => {
                      setValues({ ...values, target_date: target_date ?? "" })
                      updateProject.reset()
                    }}
                    readOnly={!canUpdate}
                  />
                  {fieldErrors.has("target_date") && (
                    <SdkFieldError id="project-settings-target-date-error" className="text-sm font-normal text-destructive">
                      {t("errors.VALIDATION_FAILED")}
                    </SdkFieldError>
                  )}
                </SdkField>
              </div>
              {updateProject.isError && !hasVisibleFieldErrors && (
                <ErrorAlert error={updateProject.error} />
              )}
              {canUpdate && (
                <div className="flex flex-wrap gap-2">
                  <Button type="submit" disabled={!hasChanges || updateProject.isPending}>
                    {updateProject.isPending
                      ? t("common.saving")
                      : t("projectSettings.save")}
                  </Button>
                </div>
              )}
            </FieldGroup>
          </form>
        </CardContent>
      </Card>
      {project.can.read_members && (
        <ProjectMembers
          workspaceSlug={workspaceSlug}
          project={project}
        />
      )}
      {canArchive && (
        <ArchiveCard
          title={t("archive.projectCardTitle")}
          description={t("archive.projectCardDescription")}
          archived={archived}
          archivePending={archiveProject.isPending}
          unarchivePending={unarchiveProject.isPending}
          archiveError={archiveProject.error}
          unarchiveError={unarchiveProject.error}
          onArchive={archive}
          onUnarchive={unarchive}
          onOpenArchive={() => archiveProject.reset()}
          confirmTitle={t("archive.confirmProjectTitle", { name: project.name })}
          confirmDescription={t("archive.confirmProjectDescription")}
          hasUnsavedChanges={hasChanges}
          note={
            workspace.archived_at
              ? t("archive.projectUnarchiveWorkspaceArchived")
              : undefined
          }
        />
      )}
    </div>
  )
}
