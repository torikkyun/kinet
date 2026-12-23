import type { AssignableRole } from "@/api/endpoints/projects"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"

const NULL_ROLE = "__null_role__"

export function RoleSelect({
  id,
  roles,
  currentRole,
  value,
  onValueChange,
  placeholder,
  nullLabel,
  disabled,
  ariaInvalid,
  ariaDescribedBy,
}: {
  id: string
  roles: AssignableRole[]
  currentRole?: Pick<AssignableRole, "id" | "name">
  value: string | null
  onValueChange: (value: string | null) => void
  placeholder?: string
  nullLabel?: string
  disabled?: boolean
  ariaInvalid?: boolean
  ariaDescribedBy?: string
}) {
  const items = roles.map((role) => ({ value: role.id, label: role.name }))
  const currentRoleMissing =
    currentRole != null && !roles.some((role) => role.id === currentRole.id)
  const currentRoleItem = currentRoleMissing
    ? [{ value: currentRole.id, label: currentRole.name }]
    : []
  const roleItems = [...items, ...currentRoleItem]
  const selectItems = nullLabel
    ? [{ value: NULL_ROLE, label: nullLabel }, ...roleItems]
    : roleItems
  const selectedValue = nullLabel && value === null ? NULL_ROLE : value

  return (
    <Select
      items={selectItems}
      value={selectedValue}
      onValueChange={(selected) =>
        onValueChange(selected === NULL_ROLE ? null : selected)
      }
      disabled={disabled}
    >
      <SelectTrigger
        id={id}
        className="w-full"
        aria-invalid={ariaInvalid || undefined}
        aria-describedby={ariaDescribedBy}
      >
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          {nullLabel && <SelectItem value={NULL_ROLE}>{nullLabel}</SelectItem>}
          {roleItems.map((item) => (
            <SelectItem
              key={item.value}
              value={item.value}
              disabled={currentRoleMissing && item.value === currentRole?.id}
            >
              {item.label}
            </SelectItem>
          ))}
        </SelectGroup>
      </SelectContent>
    </Select>
  )
}
