import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { XIcon } from "lucide-react"

import { ApiError } from "@/api/client";
import type {
  MemberProjectRead,
  WorkspaceMember,
} from "@/api/endpoints/members";
import type { Project } from "@/api/endpoints/projects";
import { getApiFieldErrors } from "@/api/field-errors";
import { ErrorAlert } from "@/components/error-alert";
import { NotFound } from "@/components/not-found";
import { RoleSelect } from "@/components/role-select";
import { Button } from "@/components/ui/button";
import {
  DialogClose,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import {
  useAssignableRoles,
  useRemoveProjectOverride,
  useUpdateProjectMember,
} from "@/hooks/use-projects";

type OverrideMember = Pick<WorkspaceMember, "user_id" | "name" | "email"> &
  Pick<MemberProjectRead, "is_override" | "role_id" | "role_name">;

export function OverrideDialog({
  workspaceSlug,
  project,
  member,
  onClose,
}: {
  workspaceSlug: string;
  project: Project;
  member: OverrideMember;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const roles = useAssignableRoles(workspaceSlug, project.key);
  const update = useUpdateProjectMember(workspaceSlug, project.key);
  const [roleId, setRoleId] = useState<string | null>(null);
  const fieldErrors = getApiFieldErrors(update.error);
  const options =
    roles.data?.items.filter(
      (role) => !member.is_override || role.id !== member.role_id,
    ) ?? [];
  const selectedRole = options.find((role) => role.id === roleId);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedRole || update.isPending) return;

    try {
      const updated = await update.mutateAsync({
        userId: member.user_id,
        roleId: selectedRole.id,
      });
      toast.success(
        t("members.toast.projectRoleUpdated", {
          name: updated.name || updated.email,
          role: updated.role_name,
          project: project.key,
        }),
      );
      onClose();
    } catch {
      // Keep the selected role and mutation error visible.
    }
  }

  if (roles.error instanceof ApiError && roles.error.status === 404) {
    return <NotFound />;
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !update.isPending) onClose();
      }}
    >
      <DialogContent showCloseButton={false}>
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
        <form onSubmit={submit} className="contents">
          <DialogHeader>
            <DialogTitle>
              {t(
                member.is_override
                  ? "members.changeOverride"
                  : "members.setOverride",
                {
                  project: project.key,
                },
              )}
            </DialogTitle>
            <DialogDescription>
              {t("members.overrideDescription", { project: project.name })}
            </DialogDescription>
          </DialogHeader>
          <FieldGroup>
            <Field data-invalid={fieldErrors.has("role_id") || undefined}>
              <FieldLabel htmlFor="project-member-override-role">
                {t("members.roleFor", {
                  name: member.name || member.email,
                  project: project.name,
                })}
              </FieldLabel>
              {roles.isLoading ? (
                <Skeleton className="h-10 w-full" />
              ) : (
                <RoleSelect
                  id="project-member-override-role"
                  roles={options}
                  value={roleId}
                  onValueChange={(value) => {
                    setRoleId(value);
                    update.reset();
                  }}
                  placeholder={t("members.chooseRole")}
                  disabled={
                    roles.isError ||
                    roles.isFetching ||
                    update.isPending ||
                    options.length === 0
                  }
                  ariaInvalid={fieldErrors.has("role_id")}
                  ariaDescribedBy={
                    fieldErrors.has("role_id")
                      ? "project-member-override-role-error"
                      : undefined
                  }
                />
              )}
              <FieldDescription role="status">
                {t("members.currentProjectRole", {
                  role: member.role_name ?? t("members.noRole"),
                  source: t(
                    member.is_override
                      ? "members.projectOverride"
                      : "members.workspaceRole",
                  ),
                })}
                {selectedRole &&
                  ` ${t("members.afterOverride", { role: selectedRole.name })}`}
              </FieldDescription>
              {fieldErrors.has("role_id") && (
                <FieldError id="project-member-override-role-error">
                  {t("errors.VALIDATION_FAILED")}
                </FieldError>
              )}
              {!roles.isLoading && !roles.isError && options.length === 0 && (
                <FieldDescription>
                  {t("members.noAssignableRoles")}
                </FieldDescription>
              )}
            </Field>
            {roles.isError && (
              <div className="flex flex-col gap-2">
                <ErrorAlert error={roles.error} />
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => void roles.refetch()}
                >
                  {t("common.retry")}
                </Button>
              </div>
            )}
            {update.isError && !fieldErrors.has("role_id") && (
              <ErrorAlert error={update.error} />
            )}
          </FieldGroup>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={onClose}
              disabled={update.isPending}
            >
              {t("projects.cancel")}
            </Button>
            <Button
              type="submit"
              disabled={
                !selectedRole ||
                roles.isLoading ||
                roles.isFetching ||
                roles.isError ||
                update.isPending
              }
            >
              {update.isPending
                ? t("common.saving")
                : t("members.saveOverride")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function RemoveOverrideDialog({
  workspaceSlug,
  project,
  member,
  workspaceRoleName,
  onClose,
}: {
  workspaceSlug: string;
  project: Project;
  member: OverrideMember;
  workspaceRoleName?: string | null;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const remove = useRemoveProjectOverride(workspaceSlug, project.key);
  const roleName = member.role_name ?? t("members.noRole");

  async function confirm() {
    if (remove.isPending) return;
    try {
      await remove.mutateAsync(member.user_id);
      toast.success(
        t("members.toast.overrideRemoved", {
          name: member.name || member.email,
          project: project.key,
        }),
      );
      onClose();
    } catch {
      // Keep the confirmation open so the API error is visible.
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !remove.isPending) onClose();
      }}
    >
      <DialogContent showCloseButton={false}>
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
        <DialogHeader>
          <DialogTitle>
            {t("members.removeOverrideTitle", {
              name: member.name || member.email,
              project: project.key,
            })}
          </DialogTitle>
          <DialogDescription>
            {workspaceRoleName === undefined
              ? t("members.removeOverrideDescriptionWithoutFallback", {
                  role: roleName,
                })
              : t("members.removeOverrideDescription", {
                  role: roleName,
                  fallback: workspaceRoleName ?? t("members.noRole"),
                })}
          </DialogDescription>
        </DialogHeader>
        {remove.isError && <ErrorAlert error={remove.error} />}
        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            onClick={onClose}
            disabled={remove.isPending}
          >
            {t("projects.cancel")}
          </Button>
          <Button
            type="button"
            variant="destructive"
            onClick={() => void confirm()}
            disabled={remove.isPending}
          >
            {remove.isPending
              ? t("common.removing")
              : t("members.removeOverride")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
