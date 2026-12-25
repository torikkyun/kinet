import { useRef, useState, type FormEvent } from "react"
import { Link, useNavigate, useSearch } from "@tanstack/react-router"
import { ArchiveIcon, ChevronRightIcon, PlusIcon } from "lucide-react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
import type { Workspace } from "@/api/endpoints/workspaces"
import { getApiFieldErrors } from "@/api/field-errors"
import { ErrorAlert, ErrorRetry } from "@/components/error-alert"
import { NotFound } from "@/components/not-found"
import { PageHeader } from "@/components/page-header"
import { PageLoading } from "@/components/page-loading"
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
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Switch } from "@/components/ui/switch"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { handleRowAuxClick, handleRowClick } from "@/lib/row-link"

import { suggestWorkspaceSlug } from "./workspace-form"
import { useCreateWorkspace, useGodWorkspaces } from "./hooks/use-workspace-admin"

function CreateWorkspaceForm({
  onCancel,
  onCreated,
}: {
  onCancel: () => void
  onCreated: (workspace: Workspace) => void
}) {
  const { t } = useTranslation()
  const createWorkspace = useCreateWorkspace()
  const inFlight = useRef(false)
  const [name, setName] = useState("")
  const [slug, setSlug] = useState("")
  const [manualSlug, setManualSlug] = useState(false)
  const fieldErrors = getApiFieldErrors(createWorkspace.error)
  const slugTaken =
    createWorkspace.error instanceof ApiError && createWorkspace.error.code === "SLUG_TAKEN"
  const nameInvalid = fieldErrors.has("name")
  const slugInvalid = fieldErrors.has("slug") || slugTaken
  const hasVisibleFieldErrors = nameInvalid || slugInvalid

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (inFlight.current) return

    inFlight.current = true
    createWorkspace.reset()
    try {
      const workspace = await createWorkspace.mutateAsync({
        name: name.trim(),
        slug: slug.trim(),
      })
      onCreated(workspace)
    } catch {
      // The mutation error is shown beside its field or in the form.
    } finally {
      inFlight.current = false
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("godWorkspaces.createTitle")}</CardTitle>
        <CardDescription>{t("godWorkspaces.createDescription")}</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit}>
          <FieldGroup>
            <Field data-invalid={nameInvalid || undefined}>
              <FieldLabel htmlFor="workspace-name">{t("godWorkspaces.name")}</FieldLabel>
              <Input
                id="workspace-name"
                name="name"
                value={name}
                maxLength={120}
                pattern=".*\S.*"
                aria-invalid={nameInvalid || undefined}
                aria-describedby={nameInvalid ? "workspace-name-error" : undefined}
                onChange={(event) => {
                  const nextName = event.target.value
                  setName(nextName)
                  if (!manualSlug) setSlug(suggestWorkspaceSlug(nextName))
                  createWorkspace.reset()
                }}
                required
              />
              {nameInvalid && (
                <FieldError id="workspace-name-error">{t("errors.VALIDATION_FAILED")}</FieldError>
              )}
            </Field>
            <Field data-invalid={slugInvalid || undefined}>
              <FieldLabel htmlFor="workspace-slug">{t("godWorkspaces.slug")}</FieldLabel>
              <Input
                id="workspace-slug"
                name="slug"
                value={slug}
                maxLength={40}
                minLength={2}
                pattern="[a-z0-9\-]{2,40}"
                autoCapitalize="none"
                aria-invalid={slugInvalid || undefined}
                aria-describedby={slugInvalid ? "workspace-slug-error" : undefined}
                onChange={(event) => {
                  setSlug(event.target.value)
                  setManualSlug(true)
                  createWorkspace.reset()
                }}
                required
              />
              <FieldDescription>{t("godWorkspaces.slugDescription")}</FieldDescription>
              {slugInvalid && (
                <FieldError id="workspace-slug-error">
                  {slugTaken ? t("errors.SLUG_TAKEN") : t("errors.VALIDATION_FAILED")}
                </FieldError>
              )}
            </Field>
            {createWorkspace.isError && !hasVisibleFieldErrors && (
              <ErrorAlert error={createWorkspace.error} />
            )}
            <div className="flex flex-wrap gap-2">
              <Button type="submit" disabled={createWorkspace.isPending}>
                {createWorkspace.isPending ? t("godWorkspaces.creating") : t("godWorkspaces.create")}
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={onCancel}
                disabled={createWorkspace.isPending}
              >
                {t("godWorkspaces.cancel")}
              </Button>
            </div>
          </FieldGroup>
        </form>
      </CardContent>
    </Card>
  )
}

export function GodWorkspacesPage() {
  const { t } = useTranslation()
  const workspaces = useGodWorkspaces()
  const [creating, setCreating] = useState(false)
  const navigate = useNavigate()
  const { archived } = useSearch({ from: "/_app/god/workspaces" })
  const showArchived = archived === true
  const setShowArchived = (checked: boolean) =>
    void navigate({
      to: "/god/workspaces",
      search: (previous) => ({ ...previous, archived: checked || undefined }),
    })

  if (!workspaces.data) {
    if (workspaces.isError) {
      if (workspaces.error instanceof ApiError && workspaces.error.status === 404) {
        return <NotFound />
      }
      return <ErrorRetry error={workspaces.error} onRetry={() => void workspaces.refetch()} />
    }
    return <PageLoading title={t("godNav.workspaces")} />
  }

  const allItems = workspaces.data.items
  const items = showArchived
    ? allItems
    : allItems.filter((workspace) => !workspace.archived_at)
  const onlyArchived =
    !showArchived && items.length === 0 && allItems.some((workspace) => workspace.archived_at)

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t("godNav.workspaces")}>
        {!creating && (
          <Button onClick={() => setCreating(true)}>
            <PlusIcon data-icon="inline-start" />
            {t("godWorkspaces.create")}
          </Button>
        )}
      </PageHeader>
      <Field orientation="horizontal" className="w-fit">
        <FieldLabel htmlFor="god-workspaces-show-archived">
          {t("archive.showArchived")}
        </FieldLabel>
        <Switch
          id="god-workspaces-show-archived"
          checked={showArchived}
          onCheckedChange={setShowArchived}
        />
      </Field>
      {creating && (
        <CreateWorkspaceForm
          onCancel={() => setCreating(false)}
          onCreated={(workspace) => {
            toast.success(t("godWorkspaces.createdTitle", { name: workspace.name }))
            setCreating(false)
            void navigate({ to: "/w/$workspaceSlug", params: { workspaceSlug: workspace.slug } })
          }}
        />
      )}
      {items.length === 0 ? (
        <Empty>
          <EmptyHeader>
            <EmptyMedia variant="icon">
              {onlyArchived ? <ArchiveIcon /> : <PlusIcon />}
            </EmptyMedia>
            <EmptyTitle>
              {t(onlyArchived ? "archive.hiddenWorkspacesTitle" : "godWorkspaces.emptyTitle")}
            </EmptyTitle>
            <EmptyDescription>
              {t(
                onlyArchived
                  ? "archive.hiddenWorkspacesDescription"
                  : "godWorkspaces.emptyDescription",
              )}
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <div role="region" aria-label={t("godWorkspaces.tableLabel")} className="min-w-0">
          <Table className="w-full table-fixed">
            <TableHeader>
              <TableRow>
                <TableHead className="w-1/2">{t("godWorkspaces.name")}</TableHead>
                <TableHead className="hidden w-1/3 md:table-cell">
                  {t("godWorkspaces.slug")}
                </TableHead>
                <TableHead className="w-1/2 md:w-auto">{t("godWorkspaces.status")}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map((workspace) => (
                <TableRow key={workspace.id} onClick={handleRowClick} onAuxClick={handleRowAuxClick} className="cursor-pointer">
                  <TableCell className="whitespace-normal break-words">
                    <Link
                      to="/w/$workspaceSlug"
                      params={{ workspaceSlug: workspace.slug }}
                      className="block break-words font-medium hover:underline focus-visible:rounded-sm focus-visible:outline-ring"
                      data-row-open="true"
                    >
                      {workspace.name}
                      <ChevronRightIcon aria-hidden="true" className="ml-1 inline size-4 align-middle text-muted-foreground" />
                    </Link>
                    <span className="mt-1 block break-all text-xs text-muted-foreground md:hidden">
                      {workspace.slug}
                    </span>
                  </TableCell>
                  <TableCell className="hidden break-all text-muted-foreground md:table-cell">
                    {workspace.slug}
                  </TableCell>
                  <TableCell>
                    {workspace.archived_at ? (
                      <Badge variant="secondary">{t("godWorkspaces.archived")}</Badge>
                    ) : (
                      <span>{t("godWorkspaces.active")}</span>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  )
}
