import {
  DateInput as SdkDateInput,
  DateInputSegment,
} from "@ui-sdk/react/date-input"

const dateInputClassName =
  "flex h-8 w-full min-w-0 items-center rounded-lg border border-input bg-transparent px-2.5 py-1 text-base text-foreground transition-colors outline-none focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20 data-[disabled]:pointer-events-none data-[disabled]:cursor-not-allowed data-[disabled]:bg-input/50 data-[disabled]:opacity-50 data-[invalid]:border-destructive data-[invalid]:ring-3 data-[invalid]:ring-destructive/20 md:text-sm dark:bg-input/30 dark:data-[disabled]:bg-input/80 dark:aria-invalid:border-destructive/50 dark:aria-invalid:ring-destructive/40 dark:data-[invalid]:border-destructive/50 dark:data-[invalid]:ring-destructive/40"

type DateInputProps = Omit<
  React.ComponentProps<typeof SdkDateInput>,
  "className" | "children"
>

export function DateInput(props: DateInputProps) {
  return (
    <SdkDateInput {...props} className={dateInputClassName}>
      {({ segments }) =>
        segments.map((segment) => (
          <DateInputSegment
            key={segment.key}
            segment={segment}
            className="min-w-0 field-sizing-content border-0 bg-transparent px-0 text-center tabular-nums shadow-none outline-none focus:bg-transparent focus-visible:outline-none focus-visible:ring-0 data-[type=literal]:w-auto"
          />
        ))
      }
    </SdkDateInput>
  )
}
