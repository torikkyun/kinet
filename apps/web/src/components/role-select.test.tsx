import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { RoleSelect } from "@/components/role-select"

describe("RoleSelect", () => {
  it("shows a current role that is not assignable", () => {
    render(
      <RoleSelect
        id="role"
        roles={[]}
        currentRole={{ id: "owner-id", name: "Owner" }}
        value="owner-id"
        onValueChange={() => {}}
      />,
    )

    expect(screen.getByRole("combobox").textContent).toContain("Owner")
    expect(screen.getByRole("combobox").textContent).not.toContain("owner-id")
  })
})
