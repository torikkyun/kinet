import { useRef, useState } from "react";
import type { FormEvent } from "react";
import { useBlocker } from "@tanstack/react-router";
import {
  CopyIcon,
  PencilIcon,
  PlusIcon,
  ShieldCheckIcon,
  Trash2Icon,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import { ApiError } from "@/api/client";
import type {
  PermissionCatalogEntry,
  RoleGrantInput,
  WorkspaceRole,
} from "@/api/endpoints/roles";
import { ErrorAlert } from "@/components/error-alert";
import { NotFound } from "@/components/not-found";
import { PageHeader } from "@/components/page-header";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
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
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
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
import type { Workspace } from "@/api/endpoints/workspaces";

import { RoleGrantMatrix } from "./components/role-grant-matrix";
import type { RoleGrantDraft } from "./components/role-grant-matrix";
import {
  useCloneRole,
  useCreateRole,
  useDeleteRole,
  usePermissionCatalog,
  useReplaceRoleGrants,
  useRoles,
  useUpdateRole,
} from "./hooks/use-roles";

type RoleFormMode = "create" | "rename" | "clone";
type RoleDialogMode = RoleFormMode | "delete";
type RoleFormValues = { name: string; description: string | null };
type DiscardIntent =
  | { type: "select-role"; roleId: string }
  | { type: "open-dialog"; dialog: RoleDialogMode };

function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404;
}

function errorPaths(error: unknown): string[] {
  if (!(error instanceof ApiError)) return [];
  const errors = error.params?.errors;
  if (!Array.isArray(errors)) return [];

  return [
    ...new Set(
      errors.flatMap((entry) => {
        if (
          !entry ||
          typeof entry !== "object" ||
          !("loc" in entry) ||
          !Array.isArray(entry.loc)
        ) {
          return [];
        }
        const path = entry.loc.filter(
          (part: unknown): part is string | number =>
            typeof part === "string" || typeof part === "number",
        );
        if (path.length !== entry.loc.length) return [];
        return [path[0] === "body" ? path.slice(1).join(".") : path.join(".")];
      }),
    ),
  ];
}

function hasPath(paths: string[], field: string): boolean {
  return paths.some((path) => path === field || path.startsWith(`${field}.`));
}

function grantSnapshot(grants: RoleGrantDraft[]): string {
  return JSON.stringify(
    grants
      .map((grant) => ({
        ...grant,
        field_groups:
          grant.field_groups === null
            ? null
            : [...grant.field_groups].sort(),
      }))
      .sort(
        (left, right) =>
          left.resource.localeCompare(right.resource) ||
          left.action.localeCompare(right.action),
      ),
  );
}

function changedGrantCount(
  before: RoleGrantDraft[],
  after: RoleGrantDraft[],
): number {
  const beforeByKey = new Map(
    before.map((grant) => [`${grant.resource}:${grant.action}`, grant]),
  );
  const afterByKey = new Map(
    after.map((grant) => [`${grant.resource}:${grant.action}`, grant]),
  );
  const keys = new Set([...beforeByKey.keys(), ...afterByKey.keys()]);
  return [...keys].filter((key) => {
    const oldGrant = beforeByKey.get(key);
    const newGrant = afterByKey.get(key);
    return (
      oldGrant === undefined ||
      newGrant === undefined ||
      grantSnapshot([oldGrant]) !== grantSnapshot([newGrant])
    );
  }).length;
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
                className="h-auto min-h-10 w-full justify-between whitespace-normal"
                onClick={() => onSelect(role.id)}
              >
                <span className="min-w-0 flex-1 truncate text-left">
                  {role.name}
                </span>
                <Badge variant="outline" className="shrink-0">
                  {t("roles.memberCount", {
                    count: role.workspace_member_count,
                  })}
                </Badge>
              </Button>
            </li>
          ))}
        </ul>
      </nav>
    </>
  );
}

function RoleFormDialog({
  mode,
  role,
  pending,
  error,
  onClose,
  onErrorReset,
  onSubmit,
}: {
  mode: RoleFormMode;
  role?: WorkspaceRole;
  pending: boolean;
  error: unknown;
  onClose: () => void;
  onErrorReset: () => void;
  onSubmit: (values: RoleFormValues) => Promise<void>;
}) {
  const { t } = useTranslation();
  const [name, setName] = useState(() => {
    if (mode === "create") return "";
    if (mode === "clone")
      return `${role?.name ?? ""}${t("roles.cloneNameSuffix")}`;
    return role?.name ?? "";
  });
  const [description, setDescription] = useState(
    mode === "create" ? "" : (role?.description ?? ""),
  );
  const [submitting, setSubmitting] = useState(false);
  const [emptyNameError, setEmptyNameError] = useState(false);
  const paths = errorPaths(error);
  const nameTaken =
    error instanceof ApiError && error.code === "ROLE_NAME_TAKEN";
  const nameError = emptyNameError || nameTaken || hasPath(paths, "name");
  const descriptionError = hasPath(paths, "description");
  const hasFieldError = nameError || descriptionError;
  const titles: Record<RoleFormMode, string> = {
    create: t("roles.createTitle"),
    rename: t("roles.renameTitle"),
    clone: t("roles.cloneTitle"),
  };
  const notes: Record<RoleFormMode, string> = {
    create: t("roles.createNote"),
    rename: t("roles.renameNote"),
    clone: t("roles.cloneNote"),
  };
  const submitLabels: Record<RoleFormMode, string> = {
    create: t("roles.create"),
    rename: t("roles.save"),
    clone: t("roles.clone"),
  };

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting || pending) return;
    const cleanName = name.trim();
    if (!cleanName) {
      setEmptyNameError(true);
      return;
    }

    setEmptyNameError(false);
    setSubmitting(true);
    try {
      await onSubmit({
        name: cleanName,
        description: description.trim() || null,
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !pending && !submitting) onClose();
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
                onChange={(event) => {
                  setName(event.target.value);
                  setEmptyNameError(false);
                  onErrorReset();
                }}
              />
              {emptyNameError && (
                <FieldError>
                  {t("roles.nameRequired")}
                </FieldError>
              )}
              {nameTaken && (
                <FieldError>
                  {t("errors.ROLE_NAME_TAKEN")}
                </FieldError>
              )}
              {!emptyNameError && !nameTaken && hasPath(paths, "name") && (
                <FieldError>
                  {t("errors.VALIDATION_FAILED")}
                </FieldError>
              )}
            </Field>
            {mode !== "clone" && (
              <Field data-invalid={descriptionError || undefined}>
                <FieldLabel htmlFor="role-description">
                  {t("roles.descriptionLabel")}
                </FieldLabel>
                <Input
                  id="role-description"
                  value={description}
                  disabled={pending || submitting}
                  aria-invalid={descriptionError || undefined}
                  onChange={(event) => {
                    setDescription(event.target.value);
                    onErrorReset();
                  }}
                />
                {descriptionError ? (
                  <FieldError>{t("errors.VALIDATION_FAILED")}</FieldError>
                ) : (
                  <FieldDescription>
                    {t("roles.descriptionHint")}
                  </FieldDescription>
                )}
              </Field>
            )}
          </FieldGroup>
          {error !== null && error !== undefined && !hasFieldError && (
            <ErrorAlert
              error={error}
              hint={
                paths.length
                  ? t("roles.validationAt", { fields: paths.join(", ") })
                  : undefined
              }
            />
          )}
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
  );
}

function DeleteRoleDialog({
  role,
  error,
  pending,
  onClose,
  onConfirm,
}: {
  role: WorkspaceRole;
  error: unknown;
  pending: boolean;
  onClose: () => void;
  onConfirm: () => void;
}) {
  const { t } = useTranslation();
  const roleInUse =
    error instanceof ApiError && error.code === "ROLE_IN_USE";

  return (
    <AlertDialog
      open
      onOpenChange={(open) => {
        if (!open && !pending) onClose();
      }}
    >
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>
            {roleInUse
              ? t("roles.deleteBlockedTitle", { role: role.name })
              : t("roles.deleteTitle", { role: role.name })}
          </AlertDialogTitle>
          <AlertDialogDescription>
            {roleInUse
              ? role.workspace_member_count + role.override_count > 0
                ? t("roles.deleteBlockedCounts", {
                    workspaceCount: role.workspace_member_count,
                    overrideCount: role.override_count,
                  })
                : t("roles.deleteBlockedDescription")
              : t("roles.deleteDescription")}
          </AlertDialogDescription>
        </AlertDialogHeader>
        {error !== null && error !== undefined && !roleInUse && (
          <ErrorAlert error={error} />
        )}
        <AlertDialogFooter>
          <AlertDialogCancel disabled={pending} onClick={onClose}>
            {roleInUse ? t("common.close") : t("roles.cancel")}
          </AlertDialogCancel>
          {!roleInUse && (
            <Button
              variant="destructive"
              disabled={pending}
              onClick={onConfirm}
            >
              {t("roles.delete")}
            </Button>
          )}
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}

function DiscardChangesDialog({
  open,
  onStay,
  onDiscard,
}: {
  open: boolean;
  onStay: () => void;
  onDiscard: () => void;
}) {
  const { t } = useTranslation();

  return (
      <AlertDialog open={open} onOpenChange={(next) => !next && onStay()}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
            {t("roles.discardTitle")}
            </AlertDialogTitle>
            <AlertDialogDescription>
            {t("roles.discardDescription")}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
          <AlertDialogCancel onClick={onStay}>
            {t("roles.stay")}
          </AlertDialogCancel>
          <Button variant="destructive" onClick={onDiscard}>
            {t("roles.discardChanges")}
          </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
    </AlertDialog>
  );
}

function RolesContent({
  workspaceSlug,
  workspace,
  roles,
  catalog,
}: {
  workspaceSlug: string;
  workspace: Workspace;
  roles: WorkspaceRole[];
  catalog: PermissionCatalogEntry[];
}) {
  const { t } = useTranslation();
  const [selectedRoleId, setSelectedRoleId] = useState<string>();
  const [draftState, setDraftState] = useState<{
    roleId: string;
    grants: RoleGrantDraft[];
  } | null>(null);
  const [dialog, setDialog] = useState<RoleDialogMode | null>(null);
  const [discardIntent, setDiscardIntent] = useState<DiscardIntent | null>(null);
  const [pageError, setPageError] = useState<unknown>(null);
  const deleteInFlight = useRef(false);
  const saveInFlight = useRef(false);
  const createMutation = useCreateRole(workspaceSlug);
  const updateMutation = useUpdateRole(workspaceSlug);
  const cloneMutation = useCloneRole(workspaceSlug);
  const deleteMutation = useDeleteRole(workspaceSlug);
  const grantsMutation = useReplaceRoleGrants(workspaceSlug);
  const selectedRole =
    roles.find((role) => role.id === selectedRoleId) ?? roles[0];
  let assignmentLabel = t("roles.notAssigned");
  if (selectedRole?.workspace_member_count) {
    assignmentLabel = t("roles.assignedCount", {
      count: selectedRole.workspace_member_count,
    });
  } else if (selectedRole?.override_count) {
    assignmentLabel = t("roles.notAssignedInWorkspace");
  }
  const draftGrants =
    selectedRole && draftState?.roleId === selectedRole.id
      ? draftState.grants
      : null;
  const isDirty =
    selectedRole !== undefined &&
    draftGrants !== null &&
    grantSnapshot(draftGrants) !==
      grantSnapshot(selectedRole.grants as RoleGrantDraft[]);
  const canEdit =
    selectedRole !== undefined &&
    workspace.can.manage_roles &&
    selectedRole.can.update;
  const blocker = useBlocker({
    shouldBlockFn: ({ current, next }) =>
      isDirty && current.pathname !== next.pathname,
    enableBeforeUnload: isDirty,
    withResolver: true,
  });
  const isBlockingNavigation = blocker.status === "blocked";
  const showDiscardDialog =
    isBlockingNavigation || discardIntent !== null;
  const selectedRolePaths = errorPaths(grantsMutation.error);
  const fieldGroupsError = hasPath(selectedRolePaths, "grants")
    ? selectedRolePaths.some((path) => path.includes("field_groups"))
      ? t("roles.fieldGroupsValidation")
      : undefined
    : undefined;

  function openRoleDialog(nextDialog: RoleDialogMode) {
    if (isDirty) {
      setDiscardIntent({ type: "open-dialog", dialog: nextDialog });
      return;
    }
    setPageError(null);
    if (nextDialog === "create") createMutation.reset();
    if (nextDialog === "rename") updateMutation.reset();
    if (nextDialog === "clone") cloneMutation.reset();
    if (nextDialog === "delete") deleteMutation.reset();
    setDialog(nextDialog);
  }

  function selectRole(roleId: string) {
    if (!selectedRole || roleId === selectedRole.id) return;
    if (isDirty) {
      setDiscardIntent({ type: "select-role", roleId });
      return;
    }
    setSelectedRoleId(roleId);
    setDraftState(null);
    setPageError(null);
    grantsMutation.reset();
  }

  function cancelDiscard() {
    setDiscardIntent(null);
    if (blocker.status === "blocked") blocker.reset?.();
  }

  function discardAndContinue() {
    const intent = discardIntent;
    setDraftState(null);
    grantsMutation.reset();
    setDiscardIntent(null);
    if (intent?.type === "select-role") {
      setSelectedRoleId(intent.roleId);
    } else if (intent?.type === "open-dialog") {
      setPageError(null);
      if (intent.dialog === "create") createMutation.reset();
      if (intent.dialog === "rename") updateMutation.reset();
      if (intent.dialog === "clone") cloneMutation.reset();
      if (intent.dialog === "delete") deleteMutation.reset();
      setDialog(intent.dialog);
    } else {
      blocker.proceed?.();
    }
  }

  function changeGrant(
    next: RoleGrantDraft | null,
    previous: RoleGrantDraft | undefined,
  ) {
    if (!selectedRole) return;
    grantsMutation.reset();
    setPageError(null);
    setDraftState((current) => {
      const currentGrants =
        current?.roleId === selectedRole.id
          ? current.grants
          : (selectedRole.grants as RoleGrantDraft[]);
      const changed = next ?? previous;
      if (!changed) return current;
      const key = `${changed.resource}:${changed.action}`;
      const index = currentGrants.findIndex(
        (grant) => `${grant.resource}:${grant.action}` === key,
      );
      const updated = [...currentGrants];
      if (next && index >= 0) updated[index] = next;
      else if (next) updated.push(next);
      else if (index >= 0) updated.splice(index, 1);
      return { roleId: selectedRole.id, grants: updated };
    });
  }

  function handleNotFound(error: unknown) {
    if (!isNotFound(error)) return false;
    setPageError(error);
    setSelectedRoleId(undefined);
    setDraftState(null);
    grantsMutation.reset();
    setDialog(null);
    return true;
  }

  async function submitRoleForm(values: RoleFormValues) {
    setPageError(null);
    try {
      if (dialog === "create") {
        const created = await createMutation.mutateAsync(values);
        setSelectedRoleId(created.id);
      } else if (dialog === "rename" && selectedRole) {
        await updateMutation.mutateAsync({
          roleId: selectedRole.id,
          input: values,
        });
      } else if (dialog === "clone" && selectedRole) {
        const created = await cloneMutation.mutateAsync({
          roleId: selectedRole.id,
          input: { name: values.name },
        });
        setSelectedRoleId(created.id);
      }
      setDraftState(null);
      setDialog(null);
    } catch (error) {
      handleNotFound(error);
    }
  }

  async function confirmDelete() {
    if (!selectedRole || deleteInFlight.current) return;
    deleteInFlight.current = true;
    setPageError(null);
    try {
      await deleteMutation.mutateAsync(selectedRole.id);
      setSelectedRoleId(undefined);
      setDraftState(null);
      setDialog(null);
    } catch (error) {
      handleNotFound(error);
    } finally {
      deleteInFlight.current = false;
    }
  }

  async function saveGrants() {
    if (
      !selectedRole ||
      !draftGrants ||
      !isDirty ||
      draftGrants.some((grant) => grant.field_groups === null) ||
      saveInFlight.current
    ) {
      return;
    }
    saveInFlight.current = true;
    const grants: RoleGrantInput[] = draftGrants.map((grant) => ({
      ...grant,
      field_groups: grant.field_groups ?? [],
    }));
    setPageError(null);
    try {
      await grantsMutation.mutateAsync({ roleId: selectedRole.id, grants });
      setDraftState(null);
    } catch (error) {
      handleNotFound(error);
    } finally {
      saveInFlight.current = false;
    }
  }

  const formMutation =
    dialog === "create"
      ? createMutation
      : dialog === "rename"
        ? updateMutation
        : cloneMutation;

  return (
    <>
      <div className="flex min-w-0 flex-col gap-6">
        <PageHeader
          title={t("roles.title")}
          description={t(
            workspace.can.manage_roles
              ? "roles.descriptionManage"
              : "roles.description",
            { workspace: workspace.name },
          )}
        >
          {workspace.can.manage_roles ? (
            <Button onClick={() => openRoleDialog("create")}>
              <PlusIcon data-icon="inline-start" />
              {t("roles.create")}
            </Button>
          ) : (
            <Badge variant="outline">{t("roles.readOnly")}</Badge>
          )}
        </PageHeader>
        {pageError !== null && <ErrorAlert error={pageError} />}
        {roles.length === 0 ? (
          <Empty>
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <ShieldCheckIcon />
              </EmptyMedia>
              <EmptyTitle>{t("roles.emptyTitle")}</EmptyTitle>
              <EmptyDescription>
                {workspace.can.manage_roles
                  ? t("roles.emptyManageDescription")
                  : t("roles.emptyDescription")}
              </EmptyDescription>
            </EmptyHeader>
          </Empty>
        ) : (
          <div className="grid min-w-0 items-start gap-6 lg:grid-cols-[15rem_minmax(0,1fr)]">
            {selectedRole && (
              <>
                <RoleList
                  roles={roles}
                  selectedRole={selectedRole}
                  onSelect={selectRole}
                />
                <Card className="min-w-0">
                  <CardHeader>
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="grid min-w-0 gap-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <CardTitle className="break-words">
                            {selectedRole.name}
                          </CardTitle>
                          {selectedRole.is_member_admin && (
                            <Badge variant="secondary">
                              <ShieldCheckIcon data-icon="inline-start" />
                              {t("roles.memberAdmin")}
                            </Badge>
                          )}
                          <Badge variant="outline">
                            {assignmentLabel}
                          </Badge>
                        </div>
                        <CardDescription className="break-words">
                          {selectedRole.description || t("roles.noDescription")}
                        </CardDescription>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {selectedRole.can.update && (
                          <Button
                            variant="outline"
                            onClick={() => openRoleDialog("rename")}
                          >
                            <PencilIcon data-icon="inline-start" />
                            {t("roles.rename")}
                          </Button>
                        )}
                        {selectedRole.can.clone && (
                          <Button
                            variant="outline"
                            onClick={() => openRoleDialog("clone")}
                          >
                            <CopyIcon data-icon="inline-start" />
                            {t("roles.clone")}
                          </Button>
                        )}
                        {selectedRole.can.delete && (
                          <Button
                            variant="destructive"
                            onClick={() => openRoleDialog("delete")}
                          >
                            <Trash2Icon data-icon="inline-start" />
                            {t("roles.delete")}
                          </Button>
                        )}
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-2 text-sm text-muted-foreground">
                      <span>
                        {t("roles.overrideCount", {
                          count: selectedRole.override_count,
                        })}
                      </span>
                    </div>
                  </CardHeader>
                  <CardContent className="min-w-0">
                    {grantsMutation.error !== null && (
                      <div className="mb-4">
                        <ErrorAlert
                          error={grantsMutation.error}
                          hint={
                            selectedRolePaths.length
                              ? t("roles.validationAt", {
                                  fields: selectedRolePaths.join(", "),
                                })
                              : undefined
                          }
                        />
                      </div>
                    )}
                    <RoleGrantMatrix
                      catalog={catalog}
                      grants={draftGrants ?? selectedRole.grants}
                      editable={canEdit}
                      disabled={grantsMutation.isPending}
                      fieldGroupsError={fieldGroupsError}
                      onGrantChange={canEdit ? changeGrant : undefined}
                    />
                    {canEdit && (
                      <div
                        className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3"
                        role={isDirty ? "region" : undefined}
                        aria-label={
                          isDirty ? t("roles.unsavedRegion") : undefined
                        }
                      >
                        <span className="text-sm text-muted-foreground" role="status">
                          {isDirty && draftGrants
                            ? t("roles.unsavedCount", {
                                count: changedGrantCount(
                                  selectedRole.grants,
                                  draftGrants,
                                ),
                              })
                            : t("roles.noUnsavedChanges")}
                        </span>
                        <div className="flex gap-2">
                          <Button
                            variant="outline"
                            disabled={!isDirty || grantsMutation.isPending}
                            onClick={() => {
                              setDraftState(null);
                              grantsMutation.reset();
                            }}
                          >
                            {t("roles.cancelChanges")}
                          </Button>
                          <Button
                            disabled={
                              !isDirty ||
                              grantsMutation.isPending ||
                              draftGrants?.some(
                                (grant) => grant.field_groups === null,
                              )
                            }
                            onClick={() => void saveGrants()}
                          >
                            {t("roles.save")}
                          </Button>
                        </div>
                      </div>
                    )}
                  </CardContent>
                </Card>
              </>
            )}
          </div>
        )}
      </div>
      {dialog && dialog !== "delete" && (
        <RoleFormDialog
          key={dialog}
          mode={dialog}
          role={selectedRole}
          pending={formMutation.isPending}
          error={formMutation.error}
          onClose={() => {
            formMutation.reset();
            setDialog(null);
          }}
          onErrorReset={formMutation.reset}
          onSubmit={submitRoleForm}
        />
      )}
      {dialog === "delete" && selectedRole && (
        <DeleteRoleDialog
          role={selectedRole}
          error={deleteMutation.error}
          pending={deleteMutation.isPending}
          onClose={() => {
            deleteMutation.reset();
            setDialog(null);
          }}
          onConfirm={() => void confirmDelete()}
        />
      )}
      <DiscardChangesDialog
        open={showDiscardDialog}
        onStay={cancelDiscard}
        onDiscard={discardAndContinue}
      />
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

  return (
    <RolesContent
      key={workspaceSlug}
      workspaceSlug={workspaceSlug}
      workspace={workspace}
      roles={rolesQuery.data}
      catalog={catalogQuery.data}
    />
  );
}
