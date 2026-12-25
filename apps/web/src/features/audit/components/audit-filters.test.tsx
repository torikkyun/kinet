import { cleanup, fireEvent, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

import { formatAuditDate, shortAuditId } from "../audit-utils"
import { i18n } from "@/lib/i18n"
import { AuditFilters } from "./audit-filters"

const ACTOR_ID = "00000000-0000-4000-8000-000000000042"

function filtersElement(search: Parameters<typeof AuditFilters>[0]["search"]) {
  return (
    <AuditFilters
      search={search}
      actors={[]}
      projects={[]}
      projectsLoading={false}
      showProjectFilter={false}
      updateSearch={vi.fn()}
      t={i18n.t}
      language="en"
    />
  )
}

function renderFilters(search: Parameters<typeof AuditFilters>[0]["search"]) {
  return render(filtersElement(search))
}

afterEach(() => {
  cleanup()
})

describe("AuditFilters values that match no option", () => {
  it("names an actor that is not in the list by its short id, not as all actors", () => {
    i18n.changeLanguage("en")
    renderFilters({ actor_type: "user", actor_id: ACTOR_ID })

    expect(document.querySelector("#audit-actor")?.textContent).toContain(shortAuditId(ACTOR_ID))
    expect(document.querySelector("#audit-actor")?.textContent).not.toContain(i18n.t("audit.allActors"))
  })

  it("names an actor type that is filtered but missing from the list, not as all actors", () => {
    i18n.changeLanguage("en")
    for (const actorType of ["agent", "system"] as const) {
      const { unmount } = renderFilters({ actor_type: actorType })

      expect(document.querySelector("#audit-actor")?.textContent).toContain(i18n.t(`audit.actorTypes.${actorType}`))
      expect(document.querySelector("#audit-actor")?.textContent).not.toContain(i18n.t("audit.allActors"))
      unmount()
    }
  })

  it("shows the date range when only the end date is set", () => {
    i18n.changeLanguage("en")
    renderFilters({ to: "2027-01-31" })

    expect(screen.getByText(formatAuditDate("2027-01-31", "en"))).toBeTruthy()
    expect(screen.queryByText(i18n.t("audit.allDates"))).toBeNull()
  })

  it("keeps focus in the request id field after clearing it", () => {
    i18n.changeLanguage("en")
    const { rerender } = renderFilters({ request_id: "req-1" })

    fireEvent.click(screen.getByRole("button", { name: i18n.t("audit.clearRequestId") }))
    rerender(filtersElement({}))

    expect(document.activeElement?.id).toBe("audit-request")
  })

  it("waits for the cleared render before moving focus into the request id field", () => {
    i18n.changeLanguage("en")
    const { rerender } = renderFilters({ request_id: "req-1" })

    fireEvent.click(screen.getByRole("button", { name: i18n.t("audit.clearRequestId") }))
    rerender(filtersElement({ request_id: "req-1" }))
    expect(document.activeElement?.id).not.toBe("audit-request")

    rerender(filtersElement({}))
    expect(document.activeElement?.id).toBe("audit-request")
  })
})
