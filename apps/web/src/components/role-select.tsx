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
  value,
  onValueChange,
  placeholder,
  nullLabel,
  disabled,
  ariaInvalid,
}: {
  id: string
  roles: AssignableRole[]
  value: string | null
  onValueChange: (value: string | null) => void
  placeholder?: string
  nullLabel?: string
  disabled?: boolean
  ariaInvalid?: boolean
}) {
  const items = roles.map((role) => ({ value: role.id, label: role.name }))
  const selectItems = nullLabel
    ? [{ value: NULL_ROLE, label: nullLabel }, ...items]
    : items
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
      >
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          {nullLabel && <SelectItem value={NULL_ROLE}>{nullLabel}</SelectItem>}
          {items.map((item) => (
            <SelectItem key={item.value} value={item.value}>
              {item.label}
            </SelectItem>
          ))}
        </SelectGroup>
      </SelectContent>
    </Select>
  )
}
