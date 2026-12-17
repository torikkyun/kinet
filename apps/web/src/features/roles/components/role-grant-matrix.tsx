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
  const label = `${t(`roles.resources.${permission.resource}`, { defaultValue: permission.resource })}: ${t(`roles.actions.${permission.action}`, { defaultValue: permission.action })}`;
  const canEdit = editable && onGrantChange !== undefined;

  if (canEdit) {
    const defaultScope = permission.scopes.find(isScope) ?? "all";
    return (
      <div className="flex min-w-32 flex-col gap-2">
        <Checkbox
          checked={grant !== undefined}
          aria-label={label}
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
        {grant && permission.scopes.length > 0 && (
          <Select
            value={grant.scope}
            onValueChange={(value) => {
              if (value && isScope(value))
                onGrantChange({ ...grant, scope: value }, grant);
            }}
          >
            <SelectTrigger
              aria-label={t("roles.scopeFor", { grant: label })}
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
      <span className="text-muted-foreground">{t("roles.notGranted")}</span>
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <CheckIcon aria-label={t("roles.granted")} />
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
      <FieldLegend className="sr-only">
        {t("roles.fieldGroupsTitle")}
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
              <FieldContent>
                <FieldLabel
                  htmlFor={editable && onGrantChange ? id : undefined}
                >
                  {label}
                </FieldLabel>
                <FieldDescription className="text-xs">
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
  const resources = Array.from(
    catalog.reduce((groups, permission) => {
      const group = groups.get(permission.resource) ?? [];
      group.push(permission);
      groups.set(permission.resource, group);
      return groups;
    }, new Map<string, PermissionCatalogEntry[]>()),
  );

  return (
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
      {resources.map(([resource, permissions]) => {
        const updatePermission = permissions.find(
          (permission) =>
            permission.action === "update" && permission.has_field_groups,
        );
        const updateGrant = grants.find(
          (grant) => grant.resource === resource && grant.action === "update",
        );

        return (
          <TableBody key={resource}>
            <TableRow>
              <TableHead scope="row" className="h-auto whitespace-normal">
                {t(`roles.resources.${resource}`, { defaultValue: resource })}
              </TableHead>
              {actionNames.map((action) => {
                const permission = permissions.find(
                  (item) => item.action === action,
                );
                const grant = grants.find(
                  (item) =>
                    item.resource === resource && item.action === action,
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
          </TableBody>
        );
      })}
    </Table>
  );
}
