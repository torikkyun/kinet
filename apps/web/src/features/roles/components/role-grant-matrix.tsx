import { Fragment } from "react";
import { CheckIcon, MinusIcon } from "lucide-react";
import { useTranslation } from "react-i18next";

import type {
  PermissionCatalogEntry,
  RoleGrant,
  WorkspaceRole,
} from "@/api/endpoints/roles";
import { Badge } from "@/components/ui/badge";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Field,
  FieldContent,
  FieldDescription,
  FieldLabel,
  FieldLegend,
  FieldSet,
} from "@/components/ui/field";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

const ACTION_ORDER = ["read", "create", "update", "delete"];
const FIELD_GROUPS = [
  "content",
  "state",
  "schedule",
  "assignment",
  "classification",
  "structure",
] as const satisfies readonly RoleGrant["field_groups"][number][];

type FieldGroup = (typeof FIELD_GROUPS)[number];
type PermissionResource = PermissionCatalogEntry["resource"];

const RESOURCE_SECTIONS = [
  { key: "workspace", resources: ["workspace", "role"] },
  { key: "both", resources: ["member", "audit_log"] },
  {
    key: "project",
    resources: [
      "project",
      "work_item",
      "comment",
      "state",
      "label",
      "timeline",
      "dashboard",
    ],
  },
] as const satisfies readonly {
  key: string;
  resources: readonly PermissionResource[];
}[];

const RESOURCE_NOTES: Partial<Record<PermissionResource, string>> = {
  role: "roles.resourceNotes.role",
  member: "roles.resourceNotes.member",
  comment: "roles.resourceNotes.comment",
};

type RoleGrantMatrixProps = {
  catalog: PermissionCatalogEntry[];
  grants: WorkspaceRole["grants"];
  editable?: boolean;
  onGrantChange?: (
    next: RoleGrant | null,
    previous: RoleGrant | undefined,
  ) => void;
};

function isScope(value: string): value is RoleGrant["scope"] {
  return value === "all" || value === "own" || value === "assigned";
}

function GrantCell({
  permission,
  grant,
  editable,
  onGrantChange,
}: {
  permission: PermissionCatalogEntry;
  grant: RoleGrant | undefined;
  editable: boolean;
  onGrantChange?: RoleGrantMatrixProps["onGrantChange"];
}) {
  const { t } = useTranslation();
  const resourceLabel = t(`roles.resources.${permission.resource}`, {
    defaultValue: permission.resource,
  });
  const actionLabel = t(`roles.actions.${permission.action}`, {
    defaultValue: permission.action,
  });
  const grantLabel = `${resourceLabel}: ${actionLabel}`;
  let actionNote: string | undefined;
  if (permission.resource === "member" && permission.action !== "read") {
    actionNote = t(`roles.memberActions.${permission.action}`);
  } else if (
    permission.resource === "project" &&
    permission.action === "delete"
  ) {
    actionNote = t("roles.archiveAction");
  }
  const hasWorkspaceScope =
    permission.resource === "project" && permission.action === "create";
  const canEdit = editable && onGrantChange !== undefined;

  if (canEdit) {
    const defaultScope = permission.scopes.find(isScope) ?? "all";
    return (
      <div className="flex min-w-32 flex-wrap items-center gap-2">
        <Checkbox
          checked={grant !== undefined}
          aria-label={grantLabel}
          onCheckedChange={(checked) =>
            onGrantChange(
              checked === true
                ? {
                    action: permission.action,
                    field_groups: [],
                    resource: permission.resource,
                    scope: defaultScope,
                  }
                : null,
              grant,
            )
          }
        />
        {actionNote && <span>{actionNote}</span>}
        {hasWorkspaceScope && (
          <Badge variant="outline">{t("roles.projectCreateScope")}</Badge>
        )}
        {grant && permission.scopes.length > 0 && (
          <Select
            value={grant.scope}
            onValueChange={(value) => {
              if (value && isScope(value))
                onGrantChange({ ...grant, scope: value }, grant);
            }}
          >
            <SelectTrigger
              aria-label={t("roles.scopeFor", { grant: grantLabel })}
              size="sm"
            >
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                {permission.scopes.filter(isScope).map((scope) => (
                  <SelectItem key={scope} value={scope}>
                    {t(`roles.scopes.${scope}`)}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        )}
      </div>
    );
  }

  if (!grant) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <Checkbox
          checked={false}
          disabled
          aria-label={t("roles.notGrantedFor", { grant: grantLabel })}
        />
        {actionNote && <span>{actionNote}</span>}
        {hasWorkspaceScope && (
          <Badge variant="outline">{t("roles.projectCreateScope")}</Badge>
        )}
      </div>
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <CheckIcon aria-label={t("roles.grantedFor", { grant: grantLabel })} />
      {actionNote && <span>{actionNote}</span>}
      {hasWorkspaceScope && (
        <Badge variant="outline">{t("roles.projectCreateScope")}</Badge>
      )}
      {permission.scopes.length > 0 && (
        <Badge variant={grant.scope === "all" ? "outline" : "secondary"}>
          {t(`roles.scopes.${grant.scope}`)}
        </Badge>
      )}
    </div>
  );
}

function FieldGroups({
  grant,
  editable,
  onGrantChange,
}: {
  grant: RoleGrant;
  editable: boolean;
  onGrantChange?: RoleGrantMatrixProps["onGrantChange"];
}) {
  const { t } = useTranslation();
  const allSelected = grant.field_groups.length === 0;

  function toggleFieldGroup(group: FieldGroup, checked: boolean) {
    if (!onGrantChange) return;
    const selected = allSelected ? [...FIELD_GROUPS] : grant.field_groups;
    const next = FIELD_GROUPS.filter((item) =>
      item === group ? checked : selected.includes(item),
    );
    if (next.length === 0) return;
    onGrantChange(
      {
        ...grant,
        field_groups: next.length === FIELD_GROUPS.length ? [] : next,
      },
      grant,
    );
  }

  return (
    <FieldSet className="gap-2">
      <FieldLegend variant="label">
        {allSelected
          ? t("roles.fieldGroupsAll")
          : t("roles.fieldGroupsPartial", { count: grant.field_groups.length })}
      </FieldLegend>
      <div className="grid gap-x-6 gap-y-2 sm:grid-cols-2 lg:grid-cols-3">
        {FIELD_GROUPS.map((group) => {
          const checked = allSelected || grant.field_groups.includes(group);
          const label = t(`roles.fieldGroups.${group}`);
          const id = `role-field-group-${grant.resource}-${group}`;
          return (
            <Field key={group} orientation="horizontal">
              {editable && onGrantChange ? (
                <Checkbox
                  id={id}
                  checked={checked}
                  aria-label={label}
                  onCheckedChange={(value) =>
                    toggleFieldGroup(group, value === true)
                  }
                />
              ) : checked ? (
                <CheckIcon aria-label={t("roles.granted")} />
              ) : (
                <MinusIcon
                  aria-label={t("roles.notGranted")}
                  className="text-muted-foreground"
                />
              )}
              <FieldContent className="min-w-0">
                <FieldLabel
                  htmlFor={editable && onGrantChange ? id : undefined}
                >
                  {label}
                </FieldLabel>
                <FieldDescription className="min-w-0 whitespace-normal break-words text-xs">
                  {t(`roles.fieldGroupFields.${group}`)}
                </FieldDescription>
              </FieldContent>
            </Field>
          );
        })}
      </div>
    </FieldSet>
  );
}

export function RoleGrantMatrix({
  catalog,
  grants,
  editable = false,
  onGrantChange,
}: RoleGrantMatrixProps) {
  const { t } = useTranslation();
  const actionNames = [
    ...new Set(catalog.map((permission) => permission.action)),
  ].sort((left, right) => {
    const leftOrder = ACTION_ORDER.indexOf(left);
    const rightOrder = ACTION_ORDER.indexOf(right);
    if (leftOrder === -1)
      return rightOrder === -1 ? left.localeCompare(right) : 1;
    if (rightOrder === -1) return -1;
    return leftOrder - rightOrder;
  });
  const permissionsByResource = catalog.reduce((groups, permission) => {
    const group = groups.get(permission.resource) ?? [];
    group.push(permission);
    groups.set(permission.resource, group);
    return groups;
  }, new Map<PermissionResource, PermissionCatalogEntry[]>());

  return (
    <div className="min-w-0">
      <p className="mb-3 text-xs text-muted-foreground">
        {t("roles.matrixLegend")}
      </p>
      <Table className="min-w-[56rem] table-fixed">
        <TableHeader>
          <TableRow>
            <TableHead className="w-48 whitespace-normal">
              {t("roles.resource")}
            </TableHead>
            {actionNames.map((action) => (
              <TableHead key={action}>
                {t(`roles.actions.${action}`, { defaultValue: action })}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        {RESOURCE_SECTIONS.map((section) => {
          const sectionResources = section.resources.flatMap((resource) => {
            const permissions = permissionsByResource.get(resource);
            return permissions ? [{ resource, permissions }] : [];
          });
          if (sectionResources.length === 0) return null;

          return (
            <TableBody key={section.key}>
              <TableRow className="bg-muted/50 hover:bg-muted/50">
                <TableCell
                  colSpan={actionNames.length + 1}
                  className="whitespace-normal"
                >
                  <span className="font-medium">
                    {t(`roles.sections.${section.key}.title`)}
                  </span>
                  <span className="text-muted-foreground">
                    {" "}
                    · {t(`roles.sections.${section.key}.description`)}
                  </span>
                </TableCell>
              </TableRow>
              {sectionResources.map(({ resource, permissions }) => {
                const updatePermission = permissions.find(
                  (permission) =>
                    permission.action === "update" &&
                    permission.has_field_groups,
                );
                const updateGrant = grants.find(
                  (grant) =>
                    grant.resource === resource && grant.action === "update",
                );
                const noteKey = RESOURCE_NOTES[resource];

                return (
                  <Fragment key={resource}>
                    <TableRow>
                      <TableHead
                        scope="row"
                        className="h-auto whitespace-normal"
                      >
                        {t(`roles.resources.${resource}`, {
                          defaultValue: resource,
                        })}
                        {noteKey && (
                          <span className="mt-1 block text-xs font-normal text-muted-foreground">
                            {t(noteKey)}
                          </span>
                        )}
                      </TableHead>
                      {actionNames.map((action) => {
                        const permission = permissions.find(
                          (item) => item.action === action,
                        );
                        const grant = grants.find(
                          (item) =>
                            item.resource === resource &&
                            item.action === action,
                        );
                        return (
                          <TableCell key={action}>
                            {permission ? (
                              <GrantCell
                                permission={permission}
                                grant={grant}
                                editable={editable}
                                onGrantChange={onGrantChange}
                              />
                            ) : (
                              <span
                                className="text-muted-foreground"
                                aria-label={t("roles.notApplicable")}
                              >
                                —
                              </span>
                            )}
                          </TableCell>
                        );
                      })}
                    </TableRow>
                    {updatePermission && updateGrant && (
                      <TableRow className="hover:bg-transparent">
                        <TableCell />
                        <TableCell
                          colSpan={actionNames.length}
                          className="whitespace-normal"
                        >
                          <FieldGroups
                            grant={updateGrant}
                            editable={editable}
                            onGrantChange={onGrantChange}
                          />
                        </TableCell>
                      </TableRow>
                    )}
                  </Fragment>
                );
              })}
            </TableBody>
          );
        })}
      </Table>
    </div>
  );
}
