import { useState } from "react";
import { ShieldCheckIcon } from "lucide-react";
import { useTranslation } from "react-i18next";

import { ApiError } from "@/api/client";
import type { WorkspaceRole } from "@/api/endpoints/roles";
import { ErrorAlert } from "@/components/error-alert";
import { NotFound } from "@/components/not-found";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { Field, FieldLabel } from "@/components/ui/field";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useCurrentWorkspace } from "@/hooks/use-current-workspace";

import { usePermissionCatalog, useRoles } from "./hooks/use-roles";
import { RoleGrantMatrix } from "./components/role-grant-matrix";

function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404;
}

function RoleList({
  roles,
  selectedRole,
  onSelect,
}: {
  roles: WorkspaceRole[];
  selectedRole: WorkspaceRole;
  onSelect: (roleId: string) => void;
}) {
  const { t } = useTranslation();
  const roleOptions = roles.map((role) => ({
    value: role.id,
    label: role.name,
  }));

  return (
    <>
      <Field className="lg:hidden">
        <FieldLabel htmlFor="role-picker">{t("roles.currentRole")}</FieldLabel>
        <Select
          items={roleOptions}
          value={selectedRole.id}
          onValueChange={(value) => value && onSelect(value)}
        >
          <SelectTrigger id="role-picker" className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {roles.map((role) => (
                <SelectItem key={role.id} value={role.id}>
                  {role.name}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </Field>
      <nav aria-label={t("roles.roleList")} className="hidden lg:block">
        <ul className="flex flex-col gap-1">
          {roles.map((role) => (
            <li key={role.id}>
              <Button
                variant={role.id === selectedRole.id ? "secondary" : "ghost"}
                aria-current={role.id === selectedRole.id ? "true" : undefined}
                className="h-auto min-h-10 w-full justify-start whitespace-normal"
                onClick={() => onSelect(role.id)}
              >
                <span className="grid min-w-0 flex-1 gap-1 text-left">
                  <span className="truncate">{role.name}</span>
                  <span className="flex flex-wrap gap-x-2 text-xs font-normal text-muted-foreground">
                    <span>
                      {t("roles.memberCount", {
                        count: role.workspace_member_count,
                      })}
                    </span>
                    <span>
                      {t("roles.overrideCount", { count: role.override_count })}
                    </span>
                  </span>
                </span>
                {role.is_member_admin && (
                  <Badge variant="outline" className="shrink-0">
                    {t("roles.memberAdmin")}
                  </Badge>
                )}
              </Button>
            </li>
          ))}
        </ul>
      </nav>
    </>
  );
}

export function RolesPage({ workspaceSlug }: { workspaceSlug: string }) {
  const { t } = useTranslation();
  const { workspace, workspaces } = useCurrentWorkspace();
  const canReadRoles =
    workspace?.slug === workspaceSlug && workspace.can.read_roles;
  const rolesQuery = useRoles(workspaceSlug, canReadRoles);
  const catalogQuery = usePermissionCatalog(canReadRoles);
  const [selectedRoleId, setSelectedRoleId] = useState<string>();

  if (!workspace) {
    if (workspaces.isLoading) return <Skeleton className="h-64 w-full" />;
    if (workspaces.isError) {
      return (
        <div className="flex flex-col items-start gap-3">
          <ErrorAlert error={workspaces.error} />
          <Button variant="outline" onClick={() => void workspaces.refetch()}>
            {t("common.retry")}
          </Button>
        </div>
      );
    }
    return <NotFound />;
  }
  if (workspace.slug !== workspaceSlug || !workspace.can.read_roles)
    return <NotFound />;

  const queryError = rolesQuery.error ?? catalogQuery.error;
  if (queryError) {
    if (isNotFound(queryError)) return <NotFound />;
    return (
      <div className="flex flex-col items-start gap-3">
        <ErrorAlert error={queryError} />
        <Button
          variant="outline"
          onClick={() => {
            void rolesQuery.refetch();
            void catalogQuery.refetch();
          }}
        >
          {t("common.retry")}
        </Button>
      </div>
    );
  }
  if (!rolesQuery.data || !catalogQuery.data)
    return <Skeleton className="h-64 w-full" />;

  const roles = rolesQuery.data;
  if (roles.length === 0) {
    return (
      <div className="flex min-w-0 flex-col gap-6">
        <PageHeader
          title={t("roles.title")}
          description={t("roles.description", { workspace: workspace.name })}
        >
          <Badge variant="outline">{t("roles.readOnly")}</Badge>
        </PageHeader>
        <Empty>
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <ShieldCheckIcon />
            </EmptyMedia>
            <EmptyTitle>{t("roles.emptyTitle")}</EmptyTitle>
            <EmptyDescription>{t("roles.emptyDescription")}</EmptyDescription>
          </EmptyHeader>
        </Empty>
      </div>
    );
  }
  const selectedRole =
    roles.find((role) => role.id === selectedRoleId) ?? roles[0];

  return (
    <div className="flex min-w-0 flex-col gap-6">
      <PageHeader
        title={t("roles.title")}
        description={t("roles.description", { workspace: workspace.name })}
      >
        <Badge variant="outline">{t("roles.readOnly")}</Badge>
      </PageHeader>
      <div className="grid min-w-0 items-start gap-6 lg:grid-cols-[15rem_minmax(0,1fr)]">
        <RoleList
          roles={roles}
          selectedRole={selectedRole}
          onSelect={setSelectedRoleId}
        />
        <Card className="min-w-0">
          <CardHeader>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="grid min-w-0 gap-1">
                <CardTitle className="break-words">
                  {selectedRole.name}
                </CardTitle>
                <CardDescription className="break-words">
                  {selectedRole.description || t("roles.noDescription")}
                </CardDescription>
              </div>
              {selectedRole.is_member_admin && (
                <Badge variant="secondary">
                  <ShieldCheckIcon data-icon="inline-start" />
                  {t("roles.memberAdmin")}
                </Badge>
              )}
            </div>
            <div className="flex flex-wrap gap-2 text-sm text-muted-foreground">
              <span>
                {t("roles.memberCount", {
                  count: selectedRole.workspace_member_count,
                })}
              </span>
              <span aria-hidden>·</span>
              <span>
                {t("roles.overrideCount", {
                  count: selectedRole.override_count,
                })}
              </span>
            </div>
          </CardHeader>
          <CardContent className="min-w-0">
            <RoleGrantMatrix
              catalog={catalogQuery.data}
              grants={selectedRole.grants}
            />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
