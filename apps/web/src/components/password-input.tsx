import { useTranslation } from "react-i18next"
import { EyeIcon, EyeOffIcon } from "lucide-react"
import {
  PasswordInput as SdkPasswordInput,
  PasswordInputControl,
  PasswordInputToggle,
} from "@ui-sdk/react/password-input"

import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"

type PasswordInputProps = Omit<
  React.ComponentProps<"input">,
  "className" | "onChange" | "type" | "value"
> & {
  value: string
  onValueChange: (value: string) => void
}

export function PasswordInput({
  autoComplete,
  disabled,
  form,
  name,
  onValueChange,
  readOnly,
  required,
  value,
  ...inputProps
}: PasswordInputProps) {
  const { t } = useTranslation()

  return (
    <SdkPasswordInput
      className="relative w-full min-w-0"
      autoComplete={autoComplete}
      disabled={disabled}
      form={form}
      name={name}
      onValueChange={onValueChange}
      readOnly={readOnly}
      required={required}
      value={value}
    >
      <PasswordInputControl render={<Input {...inputProps} className="pr-10" />} />
      <PasswordInputToggle
        render={(props, state) => (
          <Button
            {...props}
            type="button"
            variant="ghost"
            size="icon-sm"
            className="absolute top-1/2 right-0 -translate-y-1/2"
            aria-label={t("common.togglePasswordVisibility")}
            aria-pressed={state.visible}
          >
            {state.visible ? <EyeOffIcon aria-hidden="true" /> : <EyeIcon aria-hidden="true" />}
          </Button>
        )}
      />
    </SdkPasswordInput>
  )
}
