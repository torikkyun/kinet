import type { MouseEvent } from "react"
import { afterEach, describe, expect, it, vi } from "vitest"

import { handleRowAuxClick, handleRowClick } from "@/lib/row-link"

function renderRow() {
  const row = document.createElement("li")
  row.innerHTML =
    '<span class="text">Card text</span><a href="/w/acme/p/ops" data-row-open="true">Ops</a><button type="button">Edit</button>'
  document.body.append(row)
  const link = row.querySelector("a") as HTMLAnchorElement
  const button = row.querySelector("button") as HTMLButtonElement
  const text = row.querySelector(".text") as HTMLElement
  return { row, link, button, text }
}

function event(
  target: HTMLElement,
  row: HTMLElement,
  init: Partial<{ ctrlKey: boolean; metaKey: boolean; shiftKey: boolean; button: number }> = {},
) {
  return { target, currentTarget: row, ctrlKey: false, metaKey: false, shiftKey: false, button: 0, stopPropagation: () => {}, ...init } as unknown as MouseEvent<HTMLElement>
}

afterEach(() => {
  document.body.innerHTML = ""
  vi.restoreAllMocks()
})

describe("handleRowClick", () => {
  it("clicks the primary link when plain content in the row is clicked", () => {
    const { row, link, text } = renderRow()
    const onLinkClick = vi.fn((click: globalThis.MouseEvent) => click.preventDefault())
    link.addEventListener("click", onLinkClick)

    handleRowClick(event(text, row))

    expect(onLinkClick).toHaveBeenCalledTimes(1)
  })

  it("stops the click where it acts, so an outer row does not act again", () => {
    const { row, text } = renderRow()
    const stopPropagation = vi.fn()

    handleRowClick({ ...event(text, row), stopPropagation } as unknown as MouseEvent<HTMLElement>)

    expect(stopPropagation).toHaveBeenCalledTimes(1)
  })

  it("leaves clicks on inner controls to those controls", () => {
    const { row, link, button } = renderRow()
    const onLinkClick = vi.fn()
    link.addEventListener("click", onLinkClick)

    handleRowClick(event(button, row))
    handleRowClick(event(link, row))

    expect(onLinkClick).not.toHaveBeenCalled()
  })

  it("leaves clicks alone while text is selected", () => {
    const { row, link, text } = renderRow()
    const onLinkClick = vi.fn()
    link.addEventListener("click", onLinkClick)
    vi.spyOn(window, "getSelection").mockReturnValue({ toString: () => "Card" } as Selection)

    handleRowClick(event(text, row))

    expect(onLinkClick).not.toHaveBeenCalled()
  })

  it("opens the link in a new tab for Ctrl, Meta and Shift clicks", () => {
    const { row, text } = renderRow()
    const open = vi.spyOn(window, "open").mockReturnValue(null)

    handleRowClick(event(text, row, { ctrlKey: true }))
    handleRowClick(event(text, row, { metaKey: true }))
    handleRowClick(event(text, row, { shiftKey: true }))

    expect(open).toHaveBeenCalledTimes(3)
    expect(open).toHaveBeenCalledWith("http://localhost:3000/w/acme/p/ops", "_blank")
  })
})

describe("handleRowAuxClick", () => {
  it("opens the primary link in a new tab on a middle click", () => {
    const { row, text } = renderRow()
    const open = vi.spyOn(window, "open").mockReturnValue(null)

    handleRowAuxClick(event(text, row, { button: 1 }))
    handleRowAuxClick(event(text, row, { button: 2 }))

    expect(open).toHaveBeenCalledTimes(1)
  })
})
