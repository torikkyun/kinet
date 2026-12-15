import { useEffect, useRef, useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { DateInput } from "@ui-sdk/react/date-input"
import {
  Field as SdkField,
  FieldError as SdkFieldError,
  FieldLabel as SdkFieldLabel,
} from "@ui-sdk/react/field"

import { ApiError } from "@/api/client"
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
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Textarea } from "@/components/ui/textarea"
import { useCurrentWorkspace } from "@/hooks/use-current-workspace"
import { useProject, useUpdateProject } from "@/hooks/use-projects"

import { projectFormValues, projectUpdateFromForm, type ProjectFormValues } from "./project-form"
import { ProjectMembers } from "./project-members"

const dateInputClassName =
  "flex h-8 w-full min-w-0 items-center rounded-lg border border-input bg-transparent px-2.5 py-1 text-base text-foreground transition-colors outline-none focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20 data-[disabled]:pointer-events-none data-[disabled]:cursor-not-allowed data-[disabled]:bg-input/50 data-[disabled]:opacity-50 data-[invalid]:border-destructive data-[invalid]:ring-3 data-[invalid]:ring-destructive/20 md:text-sm dark:bg-input/30 dark:data-[disabled]:bg-input/80 dark:aria-invalid:border-destructive/50 dark:aria-invalid:ring-destructive/40 dark:data-[invalid]:border-destructive/50 dark:data-[invalid]:ring-destructive/40"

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

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!hasChanges) return
    updateProject.reset()
    try {
      const updatedProject = await updateProject.mutateAsync(changes)
      baselineProject.current = updatedProject
      setValues(projectFormValues(updatedProject))
    } catch {
      // The mutation error stays visible beside the field or in the form.
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={project.name}
        description={t("projectSettings.description", { key: project.key })}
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
                  onChange={(event) => {
                    setValues({ ...values, name: event.target.value })
                    updateProject.reset()
                  }}
                  disabled={!canUpdate}
                  required
                />
                {fieldErrors.has("name") && (
                  <FieldError>{t("errors.VALIDATION_FAILED")}</FieldError>
                )}
              </Field>
              <Field data-invalid={fieldErrors.has("description") || undefined}>
                <FieldLabel htmlFor="project-settings-description">
                  {t("projectSettings.descriptionLabel")}
                </FieldLabel>
                <Textarea
                  id="project-settings-description"
                  name="description"
                  value={values.description}
                  aria-invalid={fieldErrors.has("description") || undefined}
                  onChange={(event) => {
                    setValues({ ...values, description: event.target.value })
                    updateProject.reset()
                  }}
                  disabled={!canUpdate}
                />
                {fieldErrors.has("description") && (
                  <FieldError>{t("errors.VALIDATION_FAILED")}</FieldError>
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
                    className={dateInputClassName}
                    value={values.start_date || null}
                    aria-invalid={fieldErrors.has("start_date") || undefined}
                    onValueChange={(start_date) => {
                      setValues({ ...values, start_date: start_date ?? "" })
                      updateProject.reset()
                    }}
                    disabled={!canUpdate}
                  />
                  {fieldErrors.has("start_date") && (
                    <SdkFieldError className="text-sm font-normal text-destructive">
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
                    className={dateInputClassName}
                    value={values.target_date || null}
                    aria-invalid={fieldErrors.has("target_date") || undefined}
                    onValueChange={(target_date) => {
                      setValues({ ...values, target_date: target_date ?? "" })
                      updateProject.reset()
                    }}
                    disabled={!canUpdate}
                  />
                  {fieldErrors.has("target_date") && (
                    <SdkFieldError className="text-sm font-normal text-destructive">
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
    </div>
  )
}
