import { useEffect, useMemo, useRef, useState } from "react"
import { ChevronRightIcon, EyeOffIcon, SearchIcon, SearchXIcon, UserPlusIcon } from "lucide-react"
import { useNavigate, useSearch } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
import type { MemberProjectRead, WorkspaceMember } from "@/api/endpoints/members"
import type { Project } from "@/api/endpoints/projects"
import { ErrorAlert, ErrorRetry } from "@/components/error-alert"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { NotFound } from "@/components/not-found"
import { PageHeader } from "@/components/page-header"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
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
import { useCurrentWorkspace } from "@/hooks/use-current-workspace"
import { useAssignableRoles, useProjects } from "@/hooks/use-projects"
import { initials } from "@/lib/initials"
import { handleRowAuxClick, handleRowClick } from "@/lib/row-link"

import { MemberDetailSheet } from "./components/member-detail-sheet"
import { MemberEmailStatus, MemberStatus } from "./components/member-status"
import { MemberInviteDialog } from "./components/member-invite-dialog"
import { useMembers, useResendMemberInvite } from "./hooks/use-members"
import { PageLoading } from "@/components/page-loading"

function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404
}

function RoleCell({ memberProject }: { memberProject: MemberProjectRead | undefined }) {
  const { t } = useTranslation()

  if (!memberProject || (!memberProject.has_access && !memberProject.is_override)) {
    return (
      <span className="flex items-center gap-1.5 whitespace-nowrap text-muted-foreground">
        <EyeOffIcon className="size-3.5 shrink-0" />
        {t("members.noProjectAccess")}
      </span>
    )
  }
  if (!memberProject.role_name) {
    return <span className="text-muted-foreground">{t("members.noRole")}</span>
  }
  return memberProject.is_override ? (
    <Badge>{memberProject.role_name}</Badge>
  ) : (
    <span>{memberProject.role_name}</span>
  )
}

function MemberRow({
  member,
  projects,
  onOpen,
  onResend,
  resendPending,
  resendError,
  resendErrorUserId,
}: {
  member: WorkspaceMember
  projects: Project[]
  onOpen: () => void
  onResend: (userId: string) => void
  resendPending: boolean
  resendError: unknown
  resendErrorUserId: string | undefined
}) {
  const { t } = useTranslation()
  const displayName = member.name || member.email
  const resendErrorForMember = resendErrorUserId === member.user_id ? resendError : null

  return (
    <TableRow onClick={onOpen} className="group cursor-pointer">
      <TableCell className="sticky left-0 z-10 w-80 min-w-64 max-w-80 whitespace-normal bg-background">
        {/* Hover tint on a layer over the opaque background: a translucent cell background lets scrolled cells show through. */}
        <div
          aria-hidden
          className="absolute inset-0 -z-10 transition-colors group-hover:bg-muted/50"
        />
        <div
          aria-hidden
          className="pointer-events-none absolute inset-y-0 right-0 w-px border-r border-border"
        />
        <div className="flex min-w-0 items-center gap-2">
          <Avatar>
            <AvatarFallback>{initials(displayName)}</AvatarFallback>
          </Avatar>
          <div className="grid min-w-0">
            <span className="break-words font-medium">{displayName}</span>
            {member.name && (
              <span className="break-all text-xs text-muted-foreground">{member.email}</span>
            )}
          </div>
        </div>
      </TableCell>
      <TableCell className="w-48 min-w-48 max-w-48 whitespace-normal">
        <div className="flex flex-col gap-1">
          <MemberStatus member={member} />
          <MemberEmailStatus
            member={member}
            showResend={
              member.can.resend_invite &&
              (!member.invite || member.invite.status === "failed")
            }
            isPending={resendPending}
            error={resendErrorForMember}
            onResend={() => onResend(member.user_id)}
          />
        </div>
      </TableCell>
      <TableCell className="w-36 min-w-36 max-w-36 whitespace-normal">
        {member.role_name ?? (
          <span className="text-muted-foreground">{t("members.noRole")}</span>
        )}
      </TableCell>
      {projects.map((project) => (
        <TableCell key={project.key} className="w-36 min-w-36 max-w-36 whitespace-normal">
          <RoleCell
            memberProject={member.projects.find(
              (item) => item.project_key === project.key,
            )}
          />
        </TableCell>
      ))}
      <TableCell className="w-10 min-w-10">
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          aria-label={t("members.openDetails", { name: displayName })}
          onClick={onOpen}
        >
          <ChevronRightIcon />
        </Button>
      </TableCell>
    </TableRow>
  )
}

function MobileMemberCard({
  member,
  projects,
  onOpen,
  onResend,
  resendPending,
  resendError,
  resendErrorUserId,
}: {
  member: WorkspaceMember
  projects: Project[]
  onOpen: () => void
  onResend: (userId: string) => void
  resendPending: boolean
  resendError: unknown
  resendErrorUserId: string | undefined
}) {
  const { t } = useTranslation()
  const displayName = member.name || member.email
  const overrideKeys = new Set(
    member.projects.filter((project) => project.is_override).map((project) => project.project_key),
  )
  const overrideProjects = projects.filter((project) => overrideKeys.has(project.key))
  const otherProject = projects.find((project) => !overrideKeys.has(project.key))
  const resendErrorForMember = resendErrorUserId === member.user_id ? resendError : null

  return (
    <article
      className="flex cursor-pointer flex-col gap-2 border-b py-3 last:border-b-0"
      onClick={handleRowClick}
      onAuxClick={handleRowAuxClick}
    >
      <Button
        type="button"
        variant="ghost"
        className="h-auto w-full min-w-0 justify-start gap-2 p-0 text-left whitespace-normal"
        aria-label={t("members.openDetails", { name: displayName })}
        data-row-open="true"
        onClick={onOpen}
      >
        <Avatar>
          <AvatarFallback>{initials(displayName)}</AvatarFallback>
        </Avatar>
        <span className="grid min-w-0 flex-1">
          <span className="break-words font-medium">{displayName}</span>
          {member.name && (
            <span className="break-all text-xs text-muted-foreground">{member.email}</span>
          )}
        </span>
        <ChevronRightIcon />
      </Button>
      {member.status !== "active" && <MemberStatus member={member} />}
      <MemberEmailStatus
        member={member}
        showResend={
          member.can.resend_invite &&
          (!member.invite || member.invite.status === "failed")
        }
        isPending={resendPending}
        error={resendErrorForMember}
        onResend={() => onResend(member.user_id)}
      />
      <dl className="grid gap-2 text-sm">
        <div className="grid grid-cols-[6rem_minmax(0,1fr)] gap-3">
          <dt className="text-muted-foreground">{t("members.workspaceShort")}</dt>
          <dd>
            {member.role_name ?? (
              <span className="text-muted-foreground">{t("members.noRole")}</span>
            )}
          </dd>
        </div>
        {overrideProjects.map((project) => (
          <div
            key={project.key}
            className="grid grid-cols-[6rem_minmax(0,1fr)] gap-3"
          >
            <dt className="text-muted-foreground">{project.key}</dt>
            <dd>
              <RoleCell
                memberProject={member.projects.find(
                  (item) => item.project_key === project.key,
                )}
              />
            </dd>
          </div>
        ))}
        {otherProject && (
          <div className="grid grid-cols-[6rem_minmax(0,1fr)] gap-3">
            <dt className="text-muted-foreground">
              {overrideProjects.length === 0
                ? t("members.allProjects")
                : t("members.otherProjects")}
            </dt>
            <dd>
              <RoleCell
                memberProject={member.projects.find(
                  (item) => item.project_key === otherProject.key,
                )}
              />
            </dd>
          </div>
        )}
      </dl>
    </article>
  )
}

export function MembersPage({ workspaceSlug }: { workspaceSlug: string }) {
  const { t } = useTranslation()
  const { workspace, workspaces } = useCurrentWorkspace()
  const hasWorkspace = workspace?.slug === workspaceSlug && workspace.can.read_members
  const members = useMembers(workspaceSlug, hasWorkspace)
  const projectsQuery = useProjects(workspaceSlug, hasWorkspace)
  const canLoadRoles = Boolean(workspace?.can.create_member || workspace?.can.update_member)
  const roles = useAssignableRoles(workspaceSlug, undefined, hasWorkspace && canLoadRoles)
  const resend = useResendMemberInvite(workspaceSlug)
  // Typing stays local so the input keeps focus; the URL copy uses replace, so keys add no history entries.
  const { q } = useSearch({ from: "/_app/w/$workspaceSlug/members" })
  const navigate = useNavigate({ from: "/w/$workspaceSlug/members" })
  const [search, setSearch] = useState(q ?? "")
  // Values this page wrote and has not yet seen come back through the URL; any other change came from outside.
  const pendingQueries = useRef<string[]>([])
  useEffect(() => {
    const value = q ?? ""
    const own = pendingQueries.current.indexOf(value)
    if (own >= 0) {
      pendingQueries.current.splice(0, own + 1)
      return
    }
    pendingQueries.current = []
    setSearch(value)
  }, [q])
  const updateSearch = (value: string) => {
    setSearch(value)
    pendingQueries.current.push(value)
    void navigate({
      search: (previous) => ({ ...previous, q: value || undefined }),
      replace: true,
    })
  }
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [inviting, setInviting] = useState(false)
  const searchRef = useRef<HTMLInputElement>(null)
  // A counter, not a flag: the list refresh can land before onRevoked, so the effect must still run.
  const [revokes, setRevokes] = useState(0)

  const projects = projectsQuery.data?.items ?? []
  const memberList = members.data?.items ?? []
  const filteredMembers = useMemo(() => {
    const needle = search.trim().toLocaleLowerCase()
    if (!needle) return memberList
    return memberList.filter((member) =>
      [
        member.name,
        member.email,
        member.role_name,
        ...member.projects.map((project) => project.role_name),
      ]
        .filter((value): value is string => Boolean(value))
        .some((value) => value.toLocaleLowerCase().includes(needle)),
    )
  }, [memberList, search])
  const selectedMember = memberList.find((member) => member.user_id === selectedId)

  // Revoking removes the row and closes the sheet, which would otherwise leave focus on body.
  useEffect(() => {
    if (!revokes) return
    // One frame later, so the sheet's return-focus step has already run.
    const frame = requestAnimationFrame(() => searchRef.current?.focus())
    return () => cancelAnimationFrame(frame)
  }, [revokes])

  async function resendInvite(userId: string) {
    resend.reset()
    try {
      const resent = await resend.mutateAsync(userId)
      toast.success(t("members.toast.resent", { name: resent.name || resent.email }))
    } catch {
      // The email status row displays the mutation error.
    }
  }

  const resendPendingFor = (userId: string) => resend.isPending && resend.variables === userId

  if (!workspaces.data) {
    if (workspaces.isError) {
      return <ErrorRetry error={workspaces.error} onRetry={() => void workspaces.refetch()} />
    }
    return <PageLoading title={t("members.title")} />
  }
  if (!hasWorkspace || !workspace) return <NotFound />
  if (isNotFound(members.error) || isNotFound(projectsQuery.error)) return <NotFound />
  if (!members.data && members.isError) {
    return <ErrorRetry error={members.error} onRetry={() => void members.refetch()} />
  }
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t("members.title")}
      >
        {workspace.can.create_member && (
          <Button onClick={() => setInviting(true)}>
            <UserPlusIcon data-icon="inline-start" />
            {t("members.invite")}
          </Button>
        )}
      </PageHeader>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative w-full sm:w-72">
          <SearchIcon className="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            ref={searchRef}
            className="pl-9"
            aria-label={t("members.search")}
            placeholder={t("members.search")}
            value={search}
            onChange={(event) => updateSearch(event.target.value)}
          />
        </div>
        <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
          <span className="flex items-center gap-1.5">
            <Badge>{t("members.roleLegend")}</Badge>
            {t("members.projectRoleLegend")}
          </span>
          <span className="flex items-center gap-1.5">
            <span className="text-sm text-foreground">{t("members.roleLegend")}</span>
            {t("members.workspaceRoleLegend")}
          </span>
        </p>
      </div>
      {members.isError && members.data && <ErrorAlert error={members.error} />}
      {projectsQuery.isError && (
        <div className="flex flex-col items-start gap-2">
          <ErrorAlert error={projectsQuery.error} />
          <Button variant="outline" onClick={() => void projectsQuery.refetch()}>
            {t("common.retry")}
          </Button>
        </div>
      )}
      {members.isLoading || projectsQuery.isLoading ? (
        <Skeleton className="h-64 w-full" role="status" aria-busy="true" aria-label={t("common.loading")} />
      ) : filteredMembers.length === 0 ? (
        <Empty>
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <SearchXIcon />
            </EmptyMedia>
            <EmptyTitle>
              {memberList.length === 0 ? t("members.emptyTitle") : t("members.emptySearchTitle")}
            </EmptyTitle>
            <EmptyDescription>
              {memberList.length === 0
                ? t("members.emptyDescription")
                : t("members.emptySearchDescription")}
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <>
          <div
            role="region"
            aria-label={t("members.tableLabel")}
            tabIndex={0}
            className="hidden min-w-0 overflow-x-auto focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring md:block [&>[data-slot=table-container]]:overflow-x-visible"
          >
            <Table className="min-w-max table-fixed">
              <TableHeader>
                <TableRow>
                  <TableHead className="sticky left-0 z-20 w-80 min-w-64 max-w-80 whitespace-normal bg-background">
                    {t("members.person")}
                    <div
                      aria-hidden
                      className="pointer-events-none absolute inset-y-0 right-0 w-px border-r border-border"
                    />
                  </TableHead>
                  <TableHead className="w-48 min-w-48 max-w-48 whitespace-normal">
                    {t("members.statusLabel")}
                  </TableHead>
                  <TableHead className="w-36 min-w-36 max-w-36 whitespace-normal">
                    {t("members.workspaceRole")}
                  </TableHead>
                  {projects.map((project) => (
                    <TableHead
                      key={project.key}
                      className="w-36 min-w-36 max-w-36 whitespace-normal"
                    >
                      <span className="flex flex-col">
                        <span>{project.key}</span>
                        <span className="max-w-36 truncate font-normal text-muted-foreground">
                          {project.name}
                        </span>
                      </span>
                    </TableHead>
                  ))}
                  <TableHead className="w-10 min-w-10">
                    <span className="sr-only">{t("members.details")}</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredMembers.map((member) => (
                  <MemberRow
                    key={member.user_id}
                    member={member}
                    projects={projects}
                    onOpen={() => setSelectedId(member.user_id)}
                    onResend={(userId) => void resendInvite(userId)}
                    resendPending={resendPendingFor(member.user_id)}
                    resendError={resend.error}
                    resendErrorUserId={resend.variables}
                  />
                ))}
              </TableBody>
            </Table>
          </div>
          <div className="md:hidden">
            {filteredMembers.map((member) => (
              <MobileMemberCard
                key={member.user_id}
                member={member}
                projects={projects}
                onOpen={() => setSelectedId(member.user_id)}
                onResend={(userId) => void resendInvite(userId)}
                resendPending={resendPendingFor(member.user_id)}
                resendError={resend.error}
                resendErrorUserId={resend.variables}
              />
            ))}
          </div>
        </>
      )}
      {inviting && (
        <MemberInviteDialog
          workspaceSlug={workspace.slug}
          workspaceName={workspace.name}
          projects={projects}
          roles={roles.data?.items ?? []}
          rolesLoading={roles.isLoading}
          rolesError={roles.error}
          onRetryRoles={() => void roles.refetch()}
          onClose={() => setInviting(false)}
        />
      )}
      {selectedMember && (
        <MemberDetailSheet
          workspaceSlug={workspace.slug}
          workspace={workspace}
          projects={projects}
          roles={roles.data?.items ?? []}
          rolesLoading={roles.isLoading}
          rolesError={roles.error}
          onRetryRoles={() => void roles.refetch()}
          member={selectedMember}
          resendPending={resendPendingFor(selectedMember.user_id)}
          resendError={resend.error}
          resendErrorUserId={resend.variables}
          onResend={(userId) => void resendInvite(userId)}
          onRevoked={() => setRevokes((n) => n + 1)}
          onClose={() => setSelectedId(null)}
        />
      )}
    </div>
  )
}
