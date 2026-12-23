import { useState, type FormEvent } from "react"
import { Link } from "@tanstack/react-router"
import { ArchiveIcon, FolderPlusIcon } from "lucide-react"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
import { getApiFieldErrors } from "@/api/field-errors"
import { ErrorAlert } from "@/components/error-alert"
import { NotFound } from "@/components/not-found"
import { PageHeader } from "@/components/page-header"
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
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Switch } from "@/components/ui/switch"
import { useCurrentWorkspace } from "@/hooks/use-current-workspace"
import { useCreateProject, useProjects } from "@/hooks/use-projects"

import { suggestProjectKey } from "./project-form"

function CreateProjectForm({
  workspaceSlug,
  onCreated,
  onCancel,
}: {
  workspaceSlug: string
  onCreated: () => void
  onCancel: () => void
}) {
  const { t } = useTranslation()
  const createProject = useCreateProject(workspaceSlug)
  const [name, setName] = useState("")
  const [key, setKey] = useState("")
  const [manualKey, setManualKey] = useState(false)
  const fieldErrors = getApiFieldErrors(createProject.error)
  const keyTaken =
    createProject.error instanceof ApiError && createProject.error.code === "PROJECT_KEY_TAKEN"
  const nameInvalid = fieldErrors.has("name")
  const keyInvalid = fieldErrors.has("key") || keyTaken
  const hasVisibleFieldErrors = nameInvalid || keyInvalid

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    createProject.reset()
    try {
      await createProject.mutateAsync({ name: name.trim(), key: key.trim().toUpperCase() })
      onCreated()
    } catch {
      // The mutation error is shown beside its field or in the form.
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("projects.createTitle")}</CardTitle>
        <CardDescription>{t("projects.createDescription")}</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit}>
          <FieldGroup>
            <Field data-invalid={nameInvalid || undefined}>
              <FieldLabel htmlFor="project-name">{t("projects.name")}</FieldLabel>
              <Input
                id="project-name"
                name="name"
                value={name}
                maxLength={120}
                pattern=".*\S.*"
                aria-invalid={nameInvalid || undefined}
                aria-describedby={nameInvalid ? "project-name-error" : undefined}
                onChange={(event) => {
                  const nextName = event.target.value
                  setName(nextName)
                  if (!manualKey) setKey(suggestProjectKey(nextName))
                  createProject.reset()
                }}
                required
              />
              {nameInvalid && (
                <FieldError id="project-name-error">{t("errors.VALIDATION_FAILED")}</FieldError>
              )}
            </Field>
            <Field data-invalid={keyInvalid || undefined}>
              <FieldLabel htmlFor="project-key">{t("projects.key")}</FieldLabel>
              <Input
                id="project-key"
                name="key"
                value={key}
                maxLength={10}
                pattern="[A-Z][A-Z0-9]{1,9}"
                autoCapitalize="characters"
                aria-invalid={keyInvalid || undefined}
                aria-describedby={keyInvalid ? "project-key-error" : undefined}
                onChange={(event) => {
                  setKey(event.target.value.toUpperCase())
                  setManualKey(true)
                  createProject.reset()
                }}
                required
              />
              <FieldDescription>{t("projects.keyDescription")}</FieldDescription>
              {keyInvalid && (
                <FieldError id="project-key-error">
                  {keyTaken ? t("errors.PROJECT_KEY_TAKEN") : t("errors.VALIDATION_FAILED")}
                </FieldError>
              )}
            </Field>
            {createProject.isError && !hasVisibleFieldErrors && (
              <ErrorAlert error={createProject.error} />
            )}
            <div className="flex flex-wrap gap-2">
              <Button type="submit" disabled={createProject.isPending}>
                {createProject.isPending ? t("projects.creating") : t("projects.create")}
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={onCancel}
                disabled={createProject.isPending}
              >
                {t("projects.cancel")}
              </Button>
            </div>
          </FieldGroup>
        </form>
      </CardContent>
    </Card>
  )
}

export function ProjectsPage() {
  const { t } = useTranslation()
  const { workspace } = useCurrentWorkspace()
  const [creating, setCreating] = useState(false)
  const [showArchived, setShowArchived] = useState(false)
  const workspaceSlug = workspace?.slug ?? ""
  const projects = useProjects(workspaceSlug, !!workspace, showArchived)
  const activeEmpty = !!workspace && !showArchived && projects.data?.items.length === 0
  const hiddenArchived = useProjects(workspaceSlug, activeEmpty, true)

  if (!workspace) return <NotFound />

  if (!projects.data) {
    if (projects.isError) {
      if (projects.error instanceof ApiError && projects.error.status === 404) return <NotFound />
      return (
        <div className="flex flex-col items-start gap-3">
          <ErrorAlert error={projects.error} />
          <Button variant="outline" onClick={() => void projects.refetch()}>
            {t("common.retry")}
          </Button>
        </div>
      )
    }
    return <Skeleton className="h-64 w-full" />
  }

  const canCreate = workspace.can.create_project
  const items = projects.data.items
  const onlyArchived =
    activeEmpty &&
    (hiddenArchived.data?.items.some((project) => project.archived_at) ?? false)

  let content
  if (activeEmpty && hiddenArchived.isPending) {
    content = <Skeleton className="h-40 w-full" />
  } else if (activeEmpty && hiddenArchived.isError) {
    content = (
      <div className="flex flex-col items-start gap-3">
        <ErrorAlert error={hiddenArchived.error} />
        <Button variant="outline" onClick={() => void hiddenArchived.refetch()}>
          {t("common.retry")}
        </Button>
      </div>
    )
  } else if (items.length === 0 && onlyArchived) {
    content = (
      <Empty>
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <ArchiveIcon />
          </EmptyMedia>
          <EmptyTitle>{t("archive.hiddenProjectsTitle")}</EmptyTitle>
          <EmptyDescription>{t("archive.hiddenProjectsDescription")}</EmptyDescription>
        </EmptyHeader>
      </Empty>
    )
  } else if (items.length === 0) {
    content = (
      <Empty>
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <FolderPlusIcon />
          </EmptyMedia>
          <EmptyTitle>{t("projects.emptyTitle")}</EmptyTitle>
          <EmptyDescription>
            {t(canCreate ? "projects.emptyCanCreate" : "projects.emptyNoCreate")}
          </EmptyDescription>
        </EmptyHeader>
        {canCreate && !creating && (
          <EmptyContent>
            <Button onClick={() => setCreating(true)}>{t("projects.create")}</Button>
          </EmptyContent>
        )}
      </Empty>
    )
  } else {
    content = (
      <ul className="grid gap-3 md:grid-cols-2">
        {items.map((project) => (
          <li key={project.id}>
            <Card className="h-full">
              <CardHeader>
                <div className="flex min-w-0 items-start justify-between gap-3">
                  <CardTitle className="min-w-0 break-words">
                    <Link
                      to="/w/$workspaceSlug/p/$projectKey/settings"
                      params={{ workspaceSlug: workspace.slug, projectKey: project.key }}
                      className="hover:underline focus-visible:rounded-sm focus-visible:outline-ring"
                    >
                      {project.name}
                    </Link>
                  </CardTitle>
                  <div className="flex shrink-0 flex-wrap items-center justify-end gap-2">
                    {project.archived_at && (
                      <Badge variant="secondary">{t("archive.archivedBadge")}</Badge>
                    )}
                    <Badge variant="outline">{project.key}</Badge>
                  </div>
                </div>
                <CardDescription className="break-words">
                  {project.description || t("projects.noDescription")}
                </CardDescription>
              </CardHeader>
              {(project.start_date || project.target_date) && (
                <CardContent>
                  <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
                    {project.start_date && (
                      <>
                        <dt className="text-muted-foreground">{t("projects.startDate")}</dt>
                        <dd>{project.start_date}</dd>
                      </>
                    )}
                    {project.target_date && (
                      <>
                        <dt className="text-muted-foreground">{t("projects.targetDate")}</dt>
                        <dd>{project.target_date}</dd>
                      </>
                    )}
                  </dl>
                </CardContent>
              )}
            </Card>
          </li>
        ))}
      </ul>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t("projects.title")}
        description={t("projects.description", { workspace: workspace.name })}
      >
        {canCreate && !creating && (
          <Button onClick={() => setCreating(true)}>
            <FolderPlusIcon data-icon="inline-start" />
            {t("projects.create")}
          </Button>
        )}
      </PageHeader>
      <Field orientation="horizontal" className="w-fit">
        <FieldLabel htmlFor="projects-show-archived">{t("archive.showArchived")}</FieldLabel>
        <Switch
          id="projects-show-archived"
          checked={showArchived}
          onCheckedChange={setShowArchived}
        />
      </Field>
      {canCreate && creating && (
        <CreateProjectForm
          workspaceSlug={workspace.slug}
          onCreated={() => setCreating(false)}
          onCancel={() => setCreating(false)}
        />
      )}
      {content}
    </div>
  )
}
