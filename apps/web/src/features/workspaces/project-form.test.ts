import { describe, expect, it } from "vitest"

import {
  projectFormValues,
  projectUpdateFromForm,
  suggestProjectKey,
} from "@/features/workspaces/project-form"

describe("suggestProjectKey", () => {
  it("removes Vietnamese diacritics and limits keys to ten characters", () => {
    expect(suggestProjectKey("Chiến dịch QA")).toBe("CHIENDICHQ")
  })

  it("suggests a valid key when the name starts with a digit or has one character", () => {
    expect(suggestProjectKey("123 launch")).toBe("P123LAUNCH")
    expect(suggestProjectKey("A")).toBe("A1")
    expect(suggestProjectKey("—")).toBe("")
  })
})

describe("projectUpdateFromForm", () => {
  it("sends only changed fields and clears empty nullable fields", () => {
    const project = {
      name: "Alpha",
      description: "First release",
      start_date: "2026-01-01",
      target_date: "2026-12-31",
    }

    expect(
      projectUpdateFromForm(project, {
        name: "Alpha",
        description: " ",
        start_date: "",
        target_date: "2026-12-31",
      }),
    ).toEqual({ description: null, start_date: null })
  })

  it("does not send fields that are unchanged", () => {
    const project = {
      name: "Alpha",
      description: null,
      start_date: null,
      target_date: null,
    }

    expect(
      projectUpdateFromForm(project, {
        name: "Alpha",
        description: "",
        start_date: "",
        target_date: "",
      }),
    ).toEqual({})
  })
})

describe("project form date values", () => {
  it("keeps ISO dates for the date input and clears empty dates in the API update", () => {
    const project = {
      can: {
        archive: false,
        read_audit: false,
        read_work_items: false,
        create_work_item: false,
        assign_work_item: false,
        read_deleted_work_items: false,
        read_states: false,
        create_state: false,
        update_state: false,
        delete_state: false,
        read_labels: false,
        create_label: false,
        update_label: false,
        delete_label: false,
        read_members: false,
        update: true,
        update_members: false,
      },
      created_at: "2026-01-01T00:00:00Z",
      name: "Alpha",
      description: null,
      id: "project-id",
      key: "ALPHA",
      start_date: "2026-01-12",
      target_date: "2026-06-30",
      updated_at: "2026-01-01T00:00:00Z",
      workspace_id: "workspace-id",
    }

    expect(projectFormValues(project)).toMatchObject({
      start_date: "2026-01-12",
      target_date: "2026-06-30",
    })
    expect(
      projectUpdateFromForm(project, {
        ...projectFormValues(project),
        start_date: "",
        target_date: "",
      }),
    ).toEqual({ start_date: null, target_date: null })
  })
})
