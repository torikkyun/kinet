import { cleanup, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

import { formatAuditDate, shortAuditId } from "../audit-utils"
import { i18n } from "@/lib/i18n"
import { AuditFilters } from "./audit-filters"

const ACTOR_ID = "00000000-0000-4000-8000-000000000042"

function renderFilters(search: Parameters<typeof AuditFilters>[0]["search"]) {
  return render(
    <AuditFilters
      search={search}
      actors={[]}
      projects={[]}
      projectsLoading={false}
      showProjectFilter={false}
      updateSearch={vi.fn()}
      t={i18n.t}
      language="en"
    />,
  )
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

  it("shows the date range when only the end date is set", () => {
    i18n.changeLanguage("en")
    renderFilters({ to: "2027-01-31" })

    expect(screen.getByText(formatAuditDate("2027-01-31", "en"))).toBeTruthy()
    expect(screen.queryByText(i18n.t("audit.allDates"))).toBeNull()
  })
})
