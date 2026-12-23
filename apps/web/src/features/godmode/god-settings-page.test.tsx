import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import type { ReactNode } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { toast } from "sonner"

import { GodSettingsPage } from "@/features/godmode/god-settings-page"
import { i18n } from "@/lib/i18n"

vi.mock("sonner", () => ({
  toast: { success: vi.fn() },
}))

vi.mock("@tanstack/react-router", () => ({
  Link: ({ children, to }: { children: ReactNode; to: string }) => (
    <a href={to}>{children}</a>
  ),
}))

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  })
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <GodSettingsPage />
    </QueryClientProvider>,
  )
}

async function chooseTimezone(input: HTMLElement, query: string, option: string) {
  fireEvent.change(input, { target: { value: query } })
  fireEvent.keyDown(input, { key: "ArrowDown" })
  fireEvent.click(await screen.findByRole("option", { name: option }))
}

const LEGACY_TIMEZONES = {
  "Africa/Asmera": "Africa/Asmara",
  "America/Buenos_Aires": "America/Argentina/Buenos_Aires",
  "America/Catamarca": "America/Argentina/Catamarca",
  "America/Cordoba": "America/Argentina/Cordoba",
  "America/Godthab": "America/Nuuk",
  "America/Indianapolis": "America/Indiana/Indianapolis",
  "America/Jujuy": "America/Argentina/Jujuy",
  "America/Louisville": "America/Kentucky/Louisville",
  "America/Mendoza": "America/Argentina/Mendoza",
  "Asia/Calcutta": "Asia/Kolkata",
  "Asia/Katmandu": "Asia/Kathmandu",
  "Asia/Rangoon": "Asia/Yangon",
  "Asia/Saigon": "Asia/Ho_Chi_Minh",
  "Atlantic/Faeroe": "Atlantic/Faroe",
  "Europe/Kiev": "Europe/Kyiv",
  "Pacific/Enderbury": "Pacific/Kanton",
  "Pacific/Ponape": "Pacific/Pohnpei",
  "Pacific/Truk": "Pacific/Chuuk",
} as const

// Same shape as Chromium: legacy names present, Asia/Ho_Chi_Minh absent.
const CHROMIUM_TIMEZONES = [
  ...Object.keys(LEGACY_TIMEZONES),
  "America/Los_Angeles",
  "Asia/Bangkok",
  "Asia/Hong_Kong",
  "Asia/Kolkata",
  "Europe/Kyiv",
]

function mockSupportedTimezones(zones: string[]) {
  vi.spyOn(Intl, "supportedValuesOf").mockImplementation(((key: string) =>
    key === "timeZone" ? zones : []) as typeof Intl.supportedValuesOf)
}

let savedTimezone = "Asia/Ho_Chi_Minh"
let patchBodies: unknown[] = []

function defaultFetch(
  onPatch: (body: unknown) => Response = (body) => {
    savedTimezone = (body as { timezone: string }).timezone
    return jsonResponse({ timezone: savedTimezone })
  },
) {
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url === "/api/v1/instance/settings" && init?.method === "PATCH") {
      const body = JSON.parse(String(init.body)) as unknown
      patchBodies.push(body)
      return onPatch(body)
    }
    if (url === "/api/v1/instance/settings") {
      return jsonResponse({ timezone: savedTimezone })
    }
    throw new Error(`Unexpected request: ${init?.method ?? "GET"} ${url}`)
  })
}

beforeEach(() => {
  i18n.changeLanguage("en")
  vi.stubEnv("VITE_API_URL", "")
  mockSupportedTimezones(CHROMIUM_TIMEZONES)
  savedTimezone = "Asia/Ho_Chi_Minh"
  patchBodies = []
})

afterEach(() => {
  cleanup()
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  vi.mocked(toast.success).mockReset()
})

describe("GodSettingsPage", () => {
  it("shows a skeleton while settings load", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise<Response>(() => {})),
    )

    const { container } = renderPage()

    expect(container.querySelector('[data-slot="skeleton"]')).not.toBeNull()
    expect(screen.queryByLabelText("IANA timezone")).toBeNull()
  })

  it("shows the saved timezone and saves a selected IANA timezone", async () => {
    const fetchMock = defaultFetch()
    vi.stubGlobal("fetch", fetchMock)

    renderPage()
    const input = (await screen.findByLabelText("IANA timezone")) as HTMLInputElement
    const save = screen.getByRole("button", { name: "Save changes" }) as HTMLButtonElement

    expect(input.value).toBe("Asia/Ho_Chi_Minh")
    expect(save.disabled).toBe(true)

    await chooseTimezone(input, "Bangkok", "Asia/Bangkok")
    expect(input.value).toBe("Asia/Bangkok")
    expect(save.disabled).toBe(false)

    fireEvent.click(save)

    await waitFor(() => {
      expect(patchBodies).toEqual([{ timezone: "Asia/Bangkok" }])
    })
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(i18n.t("instanceSettings.saved"))
    })
    await waitFor(() => {
      expect(save.disabled).toBe(true)
    })
    expect(
      fetchMock.mock.calls.filter(([, init]) => init?.method === "PATCH"),
    ).toHaveLength(1)
  })

  it("finds another timezone after saving one (A-14)", async () => {
    vi.stubGlobal("fetch", defaultFetch())

    const first = renderPage()
    const input = (await screen.findByLabelText("IANA timezone")) as HTMLInputElement
    const save = screen.getByRole("button", { name: "Save changes" }) as HTMLButtonElement
    expect(input.value).toBe("Asia/Ho_Chi_Minh")

    await chooseTimezone(input, "Asia/Bangk", "Asia/Bangkok")
    fireEvent.click(save)
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(i18n.t("instanceSettings.saved"))
    })
    await waitFor(() => {
      expect(save.disabled).toBe(true)
    })
    expect(input.value).toBe("Asia/Bangkok")

    fireEvent.keyDown(input, { key: "ArrowDown" })
    expect(screen.getAllByRole("option").length).toBeGreaterThan(0)
    fireEvent.change(input, { target: { value: "Asia/Ho_C" } })
    expect(await screen.findByRole("option", { name: "Asia/Ho_Chi_Minh" })).not.toBeNull()
    expect(input.value).toBe("Asia/Ho_C")

    first.unmount()
    renderPage()
    const reloadedInput = (await screen.findByLabelText("IANA timezone")) as HTMLInputElement
    expect(reloadedInput.value).toBe("Asia/Bangkok")
    fireEvent.keyDown(reloadedInput, { key: "ArrowDown" })
    fireEvent.change(reloadedInput, { target: { value: "Asia/Ho_C" } })
    expect(await screen.findByRole("option", { name: "Asia/Ho_Chi_Minh" })).not.toBeNull()
    expect(reloadedInput.value).toBe("Asia/Ho_C")
  })

  it("lists no legacy Chromium timezone names (A-14)", async () => {
    vi.stubGlobal("fetch", defaultFetch())

    renderPage()
    const input = (await screen.findByLabelText("IANA timezone")) as HTMLInputElement
    fireEvent.change(input, { target: { value: "" } })
    fireEvent.keyDown(input, { key: "ArrowDown" })
    const names = screen.getAllByRole("option").map((option) => option.textContent)

    for (const legacy of Object.keys(LEGACY_TIMEZONES)) {
      expect(names).not.toContain(legacy)
    }
    for (const current of new Set(Object.values(LEGACY_TIMEZONES))) {
      expect(names.filter((name) => name === current)).toHaveLength(1)
    }
  })

  it("shows the rejected timezone message at the timezone field", async () => {
    vi.stubGlobal(
      "fetch",
      defaultFetch(() =>
        jsonResponse(
          {
            error: {
              code: "VALIDATION_FAILED",
              params: {
                errors: [{ loc: ["body", "timezone"], type: "value_error" }],
              },
              request_id: "00000000-0000-4000-8000-000000000099",
            },
          },
          422,
        ),
      ),
    )

    renderPage()
    const input = (await screen.findByLabelText("IANA timezone")) as HTMLInputElement
    await chooseTimezone(input, "Bangkok", "Asia/Bangkok")
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }))

    const message = await screen.findByText(i18n.t("instanceSettings.timezoneInvalid"))
    expect(input.getAttribute("aria-invalid")).toBe("true")
    expect(input.getAttribute("aria-describedby")).toBe("instance-timezone-error")
    expect(document.getElementById("instance-timezone-error")).toBe(message)
    expect(
      input.closest('[data-slot="field"]')?.getAttribute("data-invalid"),
    ).toBe("true")
    expect(screen.queryByText(i18n.t("auth.errorTitle"))).toBeNull()
    expect(patchBodies).toEqual([{ timezone: "Asia/Bangkok" }])
    expect((screen.getByRole("button", { name: "Save changes" }) as HTMLButtonElement).disabled).toBe(false)
  })

  it("sends other validation failures to the shared error alert", async () => {
    vi.stubGlobal(
      "fetch",
      defaultFetch(() =>
        jsonResponse(
          {
            error: {
              code: "VALIDATION_FAILED",
              params: {
                errors: [{ loc: ["body", "name"], type: "value_error" }],
              },
              request_id: "00000000-0000-4000-8000-000000000097",
            },
          },
          422,
        ),
      ),
    )

    renderPage()
    const input = (await screen.findByLabelText("IANA timezone")) as HTMLInputElement
    await chooseTimezone(input, "Bangkok", "Asia/Bangkok")
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }))

    expect(await screen.findByText(i18n.t("auth.errorTitle"))).not.toBeNull()
    expect(screen.queryByText(i18n.t("instanceSettings.timezoneInvalid"))).toBeNull()
    expect(input.getAttribute("aria-invalid")).toBeNull()
  })

  it("shows other API failures with the shared error alert", async () => {
    vi.stubGlobal(
      "fetch",
      defaultFetch(() =>
        jsonResponse(
          {
            error: {
              code: "INTERNAL_ERROR",
              params: null,
              request_id: "00000000-0000-4000-8000-000000000098",
            },
          },
          500,
        ),
      ),
    )

    renderPage()
    const input = (await screen.findByLabelText("IANA timezone")) as HTMLInputElement
    await chooseTimezone(input, "Bangkok", "Asia/Bangkok")
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }))

    expect(await screen.findByText(i18n.t("errors.INTERNAL_ERROR"))).not.toBeNull()
    expect(screen.getByText(i18n.t("auth.errorTitle"))).not.toBeNull()
    expect(input.getAttribute("aria-invalid")).toBeNull()
  })

  it("shows not found when the API hides instance settings", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(
          {
            error: {
              code: "NOT_FOUND",
              params: null,
              request_id: "00000000-0000-4000-8000-000000000097",
            },
          },
          404,
        ),
      ),
    )

    renderPage()

    expect(await screen.findByText(i18n.t("notFound.title"))).not.toBeNull()
    expect(screen.queryByLabelText("IANA timezone")).toBeNull()
  })
})
