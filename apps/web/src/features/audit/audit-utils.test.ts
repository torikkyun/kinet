import { describe, expect, it } from "vitest"

import {
  auditQuery,
  type AuditLog,
  type AuditLogList,
  type AuditResourceType,
} from "@/api/endpoints/audit"
import enTranslations from "@/locales/en.json"
import viTranslations from "@/locales/vi.json"
import {
  auditDiffChanges,
  auditDatePresetRange,
  auditFiltersFromSearch,
  auditGrantDetails,
  auditScopeChange,
  auditTimeParts,
  formatAuditDate,
  groupAuditRequests,
  localDayBounds,
  mergeAuditPages,
  displayAuditValue,
  resolveAuditNames,
  auditTargetName,
  validateGodAuditSearch,
  activeAuditFilterCount,
  validateAuditSearch,
} from "./audit-utils"

function log(
  id: string,
  requestId: string | null,
  requestCount: number,
  changes: Record<string, unknown> = {},
): AuditLog {
  return {
    id,
    occurred_at: "2026-12-20T03:00:00Z",
    actor_type: "user",
    actor_id: "00000000-0000-4000-8000-000000000001",
    workspace_id: "00000000-0000-4000-8000-000000000201",
    project_id: null,
    resource_type: "role",
    resource_id: "00000000-0000-4000-8000-000000000101",
    action: "update",
    changes,
    request_id: requestId,
    request_count: requestCount,
    ip: null,
    user_agent: null,
  }
}

function page(items: AuditLog[], names: Record<string, string>): AuditLogList {
  return { items, names, next_cursor: null }
}

const recordedAuditActions = {
  user: [
    "create",
    "register",
    "login",
    "login_failed",
    "logout",
    "activate",
    "update",
    "password_change",
    "password_reset",
    "user_enable",
    "user_disable",
    "godmode_grant",
    "godmode_revoke",
  ],
  workspace: ["create", "update", "archive", "unarchive"],
  project: ["create", "update", "archive", "unarchive"],
  role: ["create", "update", "delete"],
  role_grant: ["create", "update", "delete"],
  project_membership: ["create", "update", "delete"],
  workspace_membership: ["create", "invite", "invite_resend", "update", "delete"],
  instance_settings: ["update"],
  smtp_settings: ["create", "update"],
  email_template: ["create", "update"],
  state: ["create", "update", "delete"],
  label: ["create", "update", "delete"],
  work_item: ["create", "update", "delete", "restore"],
  work_item_link: ["create", "delete"],
  comment: ["create", "update", "delete"],
} satisfies Record<AuditResourceType, readonly string[]>

describe("audit action translations", () => {
  it("translates every action recorded by the API in both locales", () => {
    const locales = {
      vi: viTranslations.audit.actions,
      en: enTranslations.audit.actions,
    }

    for (const locale of ["vi", "en"] as const) {
      for (const resourceType of Object.keys(recordedAuditActions) as AuditResourceType[]) {
        const translations = Object.entries(locales[locale][resourceType])
        for (const action of recordedAuditActions[resourceType]) {
          const label = translations.find(([key]) => key === action)?.[1]
          expect(label, `${locale} ${resourceType}.${action}`).toBeTruthy()
          expect(label).not.toBe(action)
        }
      }
    }
  })
})

describe("audit request grouping", () => {
  it("keeps all rows with the same request together and leaves null request IDs standalone", () => {
    const records = [
      log("1", "request-a", 2),
      log("2", "request-a", 2),
      log("3", null, 1),
      log("4", null, 1),
    ]

    expect(groupAuditRequests(records).map((group) => [
      group.key,
      group.records.map((record) => record.id),
      group.requestCount,
    ])).toEqual([
      ["request-a", ["1", "2"], 2],
      ["3", ["3"], 1],
      ["4", ["4"], 1],
    ])
    expect(groupAuditRequests(records)[0].records.map((record) => [
      record.actor_id,
      record.occurred_at,
    ])).toEqual([
      ["00000000-0000-4000-8000-000000000001", "2026-12-20T03:00:00Z"],
      ["00000000-0000-4000-8000-000000000001", "2026-12-20T03:00:00Z"],
    ])
  })

  it("appends pages without losing page-local names", () => {
    const merged = mergeAuditPages([
      page([log("1", "request-a", 2)], { "role-a": "Old role" }),
      page([log("2", "request-a", 2)], { "role-b": "Deleted role" }),
    ])

    expect(merged.items.map((record) => record.id)).toEqual(["1", "2"])
    expect(merged.names).toEqual({
      "role-a": "Old role",
      "role-b": "Deleted role",
    })
    expect(groupAuditRequests(merged.items)).toHaveLength(1)
  })
})

describe("audit diff", () => {
  it("renders a null value as the localized empty label", () => {
    expect(displayAuditValue(null, {}, "(empty)")).toBe("(empty)")
  })

  it("shows changed fields and resolves IDs from the response names table", () => {
    const record = log("1", null, 1, {
      role_id: { before: null, after: "00000000-0000-4000-8000-000000000102" },
      secret: { before: "[redacted]", after: "[redacted]" },
      unchanged: { before: { first: 1, second: 2 }, after: { second: 2, first: 1 } },
      masked_change: { before: null, after: "[redacted]" },
    })

    expect(auditDiffChanges(record)).toEqual([
      ["role_id", { before: null, after: "00000000-0000-4000-8000-000000000102" }],
      ["masked_change", { before: null, after: "[redacted]" }],
    ])
    expect(resolveAuditNames(
      auditDiffChanges(record)[0][1].after,
      { "00000000-0000-4000-8000-000000000102": "Deleted role" },
    )).toBe("Deleted role")
    expect(resolveAuditNames(
      auditDiffChanges(record)[0][1].after,
      {},
    )).toBe("00000000…0102")
  })

  it("does not resolve user-typed text through inherited object keys", () => {
    const names = { "00000000-0000-4000-8000-000000000102": "Deleted role" }
    expect(displayAuditValue("constructor", names, "(empty)", "description")).toBe("constructor")
    expect(displayAuditValue("__proto__", names, "(empty)", "description")).toBe("__proto__")
    expect(displayAuditValue("constructor", names, "(empty)", "role_id")).toBe("constructor")
    expect(displayAuditValue("__proto__", names, "(empty)", "role_id")).toBe("__proto__")
  })

  it("resolves names only for _id fields", () => {
    const names = { "00000000-0000-4000-8000-000000000102": "Deleted role" }
    const roleId = "00000000-0000-4000-8000-000000000102"
    expect(displayAuditValue(roleId, names, "(empty)", "role_id")).toBe("Deleted role")
    expect(displayAuditValue(roleId, names, "(empty)", "description")).toBe(roleId)
  })

  it("uses the API role grant ID and omits technical resource/action fields", () => {
    const roleId = "00000000-0000-4000-8000-000000000102"
    const record = {
      ...log("1", null, 1, {
        resource: { before: null, after: "work_item" },
        action: { before: null, after: "read" },
        scope: { before: "own", after: "assigned" },
        field_groups: { before: ["content"], after: [] },
      }),
      resource_type: "role_grant",
      resource_id: `${roleId}:work_item:read`,
    } satisfies AuditLog

    expect(auditGrantDetails(record)).toEqual({
      roleId,
      resource: "work_item",
      action: "read",
    })
    expect(auditTargetName(record, { [roleId]: "QA outside" })).toBe("QA outside")
    expect(auditDiffChanges(record)).toEqual([
      ["scope", { before: "own", after: "assigned" }],
    ])

    const updateRecord = {
      ...record,
      resource_id: `${roleId}:work_item:update`,
    } satisfies AuditLog
    expect(auditDiffChanges(updateRecord)).toEqual([
      ["scope", { before: "own", after: "assigned" }],
      ["field_groups", { before: ["content"], after: [] }],
    ])
  })

  it("omits field groups for grants other than work_item update", () => {
    const record = {
      ...log("1", null, 1, {
        field_groups: { before: null, after: [] },
      }),
      resource_type: "role_grant",
      resource_id: "00000000-0000-4000-8000-000000000102:comment:read",
    } satisfies AuditLog

    expect(auditDiffChanges(record)).toEqual([])
  })

  it("uses readable targets for instance settings and email templates", () => {
    const settings = {
      ...log("1", null, 1),
      resource_type: "instance_settings",
      resource_id: "1",
    } satisfies AuditLog
    const template = {
      ...log("2", null, 1),
      resource_type: "email_template",
      resource_id: "invite:vi",
    } satisfies AuditLog

    expect(auditTargetName(settings, {})).toBeUndefined()
    expect(auditTargetName(template, {})).toBe("invite vi")
  })

  it("uses the failed login email when the API has no resource ID", () => {
    const failedLogin = {
      ...log("1", null, 1, {
        email: { before: null, after: "unknown@example.test" },
      }),
      resource_type: "user",
      resource_id: null,
      action: "login_failed",
    } satisfies AuditLog

    expect(auditTargetName(failedLogin, {})).toBe("unknown@example.test")
  })
})

describe("audit timestamps", () => {
  it("uses today and yesterday labels, omits the current year, and includes older years", () => {
    const now = new Date(2026, 11, 20, 12)
    const today = auditTimeParts(new Date(2026, 11, 20, 10).toISOString(), "en-US", now)
    const yesterday = auditTimeParts(new Date(2026, 11, 19, 16).toISOString(), "en-US", now)
    const sameYear = auditTimeParts(new Date(2026, 11, 10, 14).toISOString(), "en-US", now)
    const anotherYear = auditTimeParts(new Date(2025, 11, 10, 14).toISOString(), "en-US", now)
    const vietnamese = auditTimeParts(new Date(2026, 11, 17, 10).toISOString(), "vi", now)

    expect(today.relativeDay).toBe("today")
    expect(yesterday.relativeDay).toBe("yesterday")
    expect(sameYear.relativeDay).toBeNull()
    expect(sameYear.date).not.toContain("2026")
    expect(anotherYear.date).toContain("2025")
    expect(today.title).toContain("2026")
    expect(vietnamese.date).toBe("17/12")
    expect(formatAuditDate("2026-12-17", "vi")).toBe("17/12")
    expect(formatAuditDate("2026-12-17", "en-US")).toBe("12/17")
  })
})

describe("audit URL filters", () => {
  it("calculates date presets using local calendar dates", () => {
    const now = new Date(2026, 11, 20, 15, 30)

    expect(auditDatePresetRange("today", now)).toEqual({
      from: "2026-12-20",
      to: "2026-12-20",
    })
    expect(auditDatePresetRange("last7Days", now)).toEqual({
      from: "2026-12-14",
      to: "2026-12-20",
    })
    expect(auditDatePresetRange("last30Days", now)).toEqual({
      from: "2026-11-21",
      to: "2026-12-20",
    })
  })

  it("accepts only schema enum values and valid actor/date filters", () => {
    expect(validateAuditSearch({
      actor_type: "system",
      actor_id: "00000000-0000-4000-8000-000000000001",
      resource_type: "role_grant",
      from: "2026-12-01",
      to: "2026-12-31",
      project: "KIN",
      scope: "instance",
      request_id: " req-1 ",
      unknown: "ignored",
    })).toStrictEqual({
      actor_type: "system",
      actor_id: undefined,
      resource_type: "role_grant",
      from: "2026-12-01",
      to: "2026-12-31",
      project: "KIN",
      scope: undefined,
      request_id: "req-1",
    })
    expect(validateAuditSearch({
      actor_type: "not-an-actor",
      resource_type: "not-a-resource",
      from: "2026-02-30",
    })).toEqual({
      actor_type: undefined,
      actor_id: undefined,
      resource_type: undefined,
      project: undefined,
      from: undefined,
      to: undefined,
      request_id: undefined,
    })
  })

  it("converts local calendar dates to inclusive UTC instants", () => {
    const start = new Date(2026, 11, 20)
    const nextDay = new Date(2026, 11, 21)
    const bounds = localDayBounds("2026-12-20", "2026-12-20")

    expect(bounds).toEqual({
      occurred_from: start.toISOString(),
      occurred_to: new Date(nextDay.getTime() - 1).toISOString().replace(/\.999Z$/, ".999999Z"),
    })
    expect(auditFiltersFromSearch({
      from: "2026-12-20",
      to: "2026-12-20",
      request_id: "req-1",
    })).toEqual({
      occurred_from: start.toISOString(),
      occurred_to: new Date(nextDay.getTime() - 1).toISOString().replace(/\.999Z$/, ".999999Z"),
      request_id: "req-1",
    })
  })

  it("maps godmode scope to API filters and clears project when scope changes", () => {
    const instanceSearch = validateGodAuditSearch({
      scope: "instance",
      project: "PR01",
    })
    const projectSearch = validateGodAuditSearch({
      scope: "workspace:acme",
      project: "PR01",
    })

    expect(instanceSearch).toMatchObject({
      scope: "instance",
      project: undefined,
    })
    expect(auditFiltersFromSearch(instanceSearch)).toEqual({ instance_only: true })
    expect(projectSearch).toMatchObject({
      scope: "workspace:acme",
      project: "PR01",
    })
    expect(auditFiltersFromSearch(projectSearch)).toEqual({
      workspace: "acme",
      project: "PR01",
    })
    expect(auditScopeChange("instance")).toEqual({
      scope: "instance",
      project: undefined,
    })
    expect(auditScopeChange("all")).toEqual({
      scope: undefined,
      project: undefined,
    })
  })

  it("uses the API filter names and preserves the opaque cursor", () => {
    const query = new URLSearchParams(auditQuery({
      actor_type: "system",
      resource_type: "role_grant",
      project: "KIN",
      request_id: "req-1",
    }, "opaque-cursor").slice(1))

    expect(Object.fromEntries(query)).toEqual({
      limit: "50",
      cursor: "opaque-cursor",
      actor_type: "system",
      resource_type: "role_grant",
      project: "KIN",
      request_id: "req-1",
    })
  })

  it("includes the selected workspace and instance-only flag in API query params", () => {
    const query = new URLSearchParams(auditQuery({
      workspace: "acme",
      project: "PR01",
      instance_only: true,
    }, null).slice(1))

    expect(Object.fromEntries(query)).toEqual({
      limit: "50",
      workspace: "acme",
      project: "PR01",
      instance_only: "true",
    })
  })
})

describe("activeAuditFilterCount", () => {
  it("counts scope with the other filters shown on mobile", () => {
    expect(activeAuditFilterCount({ scope: "workspace:acme", resource_type: "project" })).toBe(2)
    expect(activeAuditFilterCount({ to: "2027-01-31" })).toBe(1)
    expect(activeAuditFilterCount({})).toBe(0)
  })
})
