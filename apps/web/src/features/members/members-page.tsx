import { useMemo, useState } from "react"
import { ChevronRightIcon, EyeOffIcon, SearchIcon, SearchXIcon, UserPlusIcon } from "lucide-react"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
import type { MemberProjectRead, WorkspaceMember } from "@/api/endpoints/members"
import type { Project } from "@/api/endpoints/projects"
import { ErrorAlert } from "@/components/error-alert"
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

import { MemberDetailSheet } from "./components/member-detail-sheet"
import { MemberEmailStatus, MemberStatus } from "./components/member-status"
import { MemberInviteDialog } from "./components/member-invite-dialog"
import { useMembers, useResendMemberInvite } from "./hooks/use-members"

function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404
}

function RoleCell({
  memberProject,
  t,
}: {
  memberProject: MemberProjectRead | undefined
  t: ReturnType<typeof useTranslation>["t"]
}) {
  if (!memberProject || (!memberProject.has_access && !memberProject.is_override)) {
    return (
      <span className="flex items-center gap-1.5 text-muted-foreground">
        <EyeOffIcon data-icon="inline-start" />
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
    <TableRow>
      <TableCell className="min-w-64">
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
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            className="ml-auto shrink-0"
            aria-label={t("members.openDetails", { name: displayName })}
            onClick={onOpen}
          >
            <ChevronRightIcon />
          </Button>
        </div>
      </TableCell>
      <TableCell className="min-w-48">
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
      <TableCell className="min-w-36">
        {member.role_name ?? (
          <span className="text-muted-foreground">{t("members.noRole")}</span>
        )}
      </TableCell>
      {projects.map((project) => (
        <TableCell key={project.key} className="min-w-36">
          <RoleCell
            memberProject={member.projects.find(
              (item) => item.project_key === project.key,
            )}
            t={t}
          />
        </TableCell>
      ))}
    </TableRow>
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
  const [search, setSearch] = useState("")
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [inviting, setInviting] = useState(false)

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

  async function resendInvite(userId: string) {
    resend.reset()
    try {
      await resend.mutateAsync(userId)
    } catch {
      // The email status row displays the mutation error.
    }
  }

  if (!workspaces.data) {
    if (workspaces.isError) {
      return (
        <div className="flex flex-col gap-3">
          <ErrorAlert error={workspaces.error} />
          <Button variant="outline" onClick={() => void workspaces.refetch()}>
            {t("common.retry")}
          </Button>
        </div>
      )
    }
    return <Skeleton className="h-64 w-full" />
  }
  if (!hasWorkspace || !workspace) return <NotFound />
  if (isNotFound(members.error) || isNotFound(projectsQuery.error)) return <NotFound />
  if (!members.data && members.isError) {
    return (
      <div className="flex flex-col gap-3">
        <ErrorAlert error={members.error} />
        <Button variant="outline" onClick={() => void members.refetch()}>
          {t("common.retry")}
        </Button>
      </div>
    )
  }
  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t("members.title")} description={t("members.description")}>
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
            className="pl-9"
            aria-label={t("members.search")}
            placeholder={t("members.search")}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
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
        <Skeleton className="h-64 w-full" />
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
        <Table
          aria-label={t("members.tableLabel")}
          className="min-w-max"
        >
          <TableHeader>
            <TableRow>
              <TableHead>{t("members.person")}</TableHead>
              <TableHead>{t("members.statusLabel")}</TableHead>
              <TableHead>{t("members.workspaceRole")}</TableHead>
              {projects.map((project) => (
                <TableHead key={project.key}>
                  <span className="flex flex-col">
                    <span>{project.key}</span>
                    <span className="font-normal text-muted-foreground">{project.name}</span>
                  </span>
                </TableHead>
              ))}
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
                resendPending={resend.isPending}
                resendError={resend.error}
                resendErrorUserId={resend.variables}
              />
            ))}
          </TableBody>
        </Table>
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
          resendPending={resend.isPending}
          resendError={resend.error}
          resendErrorUserId={resend.variables}
          onResend={(userId) => void resendInvite(userId)}
          onClose={() => {
            setSelectedId(null)
          }}
        />
      )}
    </div>
  )
}
