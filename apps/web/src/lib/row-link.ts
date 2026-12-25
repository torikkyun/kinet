import type { MouseEvent } from "react"

// Controls keep their own clicks; the row only forwards clicks that land on plain content.
const CONTROL_SELECTOR = [
  "a",
  "button",
  "input",
  "select",
  "textarea",
  "label",
  "summary",
  "[role='button']",
  "[role='checkbox']",
  "[role='combobox']",
  "[role='menuitem']",
  "[role='option']",
  "[role='radio']",
  "[role='switch']",
  "[contenteditable='true']",
].join(",")

function primaryTarget(event: MouseEvent<HTMLElement>): HTMLElement | null {
  const control = (event.target as HTMLElement).closest(CONTROL_SELECTOR)
  if (control && event.currentTarget.contains(control)) return null
  return event.currentTarget.querySelector<HTMLElement>("[data-row-open]")
}

// Clicking a card or row acts on its primary element (marked data-row-open), so the whole row opens the record.
export function handleRowClick(event: MouseEvent<HTMLElement>) {
  const primary = primaryTarget(event)
  if (!primary || window.getSelection()?.toString()) return
  // An expanded audit group nests its records in the group row: only the innermost row acts.
  event.stopPropagation()
  if (primary instanceof HTMLAnchorElement && (event.ctrlKey || event.metaKey || event.shiftKey)) {
    window.open(primary.href, "_blank")
    return
  }
  primary.click()
}

// Middle click opens the primary link in a new tab, as it does on a link.
export function handleRowAuxClick(event: MouseEvent<HTMLElement>) {
  const primary = primaryTarget(event)
  if (event.button !== 1 || !(primary instanceof HTMLAnchorElement)) return
  window.open(primary.href, "_blank")
}
