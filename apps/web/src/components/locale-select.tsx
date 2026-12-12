import { useTranslation } from "react-i18next"

import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { isLanguage, LANGUAGES, type Language } from "@/lib/i18n"

export function LocaleSelect({
  id,
  value,
  onValueChange,
}: {
  id: string
  value: Language
  onValueChange: (value: Language) => void
}) {
  const { t } = useTranslation()
  const items = LANGUAGES.map((language) => ({
    value: language,
    label: t(`language.${language}`),
  }))

  return (
    <Select
      items={items}
      value={value}
      onValueChange={(next) => {
        if (isLanguage(next)) onValueChange(next)
      }}
    >
      <SelectTrigger id={id} className="w-full">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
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
