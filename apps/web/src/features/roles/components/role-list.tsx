import { useTranslation } from "react-i18next"

import type { WorkspaceRole } from "@/api/endpoints/roles"
import { Button } from "@/components/ui/button"
import { Field, FieldLabel } from "@/components/ui/field"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"

export function RoleList({
  roles,
  selectedRole,
  onSelect,
}: {
  roles: WorkspaceRole[]
  selectedRole: WorkspaceRole
  onSelect: (roleId: string) => void
}) {
  const { t } = useTranslation()
  const roleOptions = roles.map((role) => ({
    value: role.id,
    label: role.name,
  }))

  return (
    <>
      <Field className="min-w-0 lg:hidden">
        <FieldLabel htmlFor="role-picker">{t("roles.currentRole")}</FieldLabel>
        <Select
          items={roleOptions}
          value={selectedRole.id}
          onValueChange={(value) => value && onSelect(value)}
        >
          <SelectTrigger id="role-picker" className="w-full">
            <SelectValue className="min-w-0 truncate" />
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
                {role.workspace_member_count > 0 && (
                  <span className="shrink-0 text-xs text-muted-foreground">
                    {t("roles.memberCount", {
                      count: role.workspace_member_count,
                    })}
                  </span>
                )}
              </Button>
            </li>
          ))}
        </ul>
      </nav>
    </>
  )
}
