import { readFile } from "node:fs/promises"

import {
  expect,
  request,
  test,
  type APIRequestContext,
  type Page,
} from "@playwright/test"

// One serial flow over the prod stack.
// It drives the UI and reads mail from Mailpit. The worker scans the outbox
// every 5 seconds, so mail checks poll instead of sleeping.

const BASE_URL = process.env.E2E_BASE_URL ?? "https://localhost"
const MAILPIT = process.env.E2E_MAILPIT_URL ?? "http://127.0.0.1:8026"
const MAIL_TIMEOUT = 45_000
// Must match the stack; CI sets it for the whole job.
const SETUP_TOKEN = process.env.KINET_PROD_SETUP_TOKEN ?? ""

const GOD = {
  name: "Godmode E2E",
  email: "god@example.com",
  password: "godmode-e2e-password",
}
const CLIENT = {
  name: "Client E2E",
  email: "client@example.com",
  password: "client-e2e-password",
  newPassword: "client-new-password",
}
const WORKSPACE = { name: "E2E Workspace", slug: "e2e-ws" }
const PROJECT_A = {
  name: "Project Alpha: long client portal, order management and partner onboarding for all regions and teams",
  key: "ALPHA",
}
const PROJECT_B = { name: "Project Bravo", key: "BRAVO" }
const ROLE_NAME = "Project reader"
const NOT_FOUND_TITLE = "Page not found"

type MailSummary = { ID: string; Subject: string; To: { Address: string }[] }

async function findMail(api: APIRequestContext, subject: string, to: string) {
  const res = await api.get(`${MAILPIT}/api/v1/messages`)
  expect(res.ok()).toBe(true)
  const { messages } = (await res.json()) as { messages: MailSummary[] }
  return messages.find(
    (mail) => mail.Subject === subject && mail.To.some((r) => r.Address === to),
  )
}

// Polls until a mail with this subject reaches `to`, then returns its link to
// `/${route}#token=...`.
async function mailLink(
  api: APIRequestContext,
  subject: string,
  to: string,
  route: "activate" | "reset",
) {
  let link = ""
  const pattern = new RegExp(`https?://[^\\s"'<>]+/${route}#token=[^\\s"'<>&]+`)
  await expect
    .poll(
      async () => {
        const found = await findMail(api, subject, to)
        if (!found) return ""
        const res = await api.get(`${MAILPIT}/api/v1/message/${found.ID}`)
        const body = (await res.json()) as { HTML: string; Text: string }
        link = `${body.HTML}\n${body.Text}`.match(pattern)?.[0] ?? ""
        return link
      },
      { timeout: MAIL_TIMEOUT, intervals: [1_000] },
    )
    .not.toBe("")
  return link
}

// The user menu trigger carries the account name in both languages.
async function switchLanguage(page: Page, option: "English" | "Tiếng Việt") {
  await page.getByRole("button", { name: new RegExp(CLIENT.name) }).click()
  await page.getByRole("menuitem", { name: /Language|Ngôn ngữ/ }).click()
  await page.getByRole("menuitemradio", { name: option, exact: true }).click()
}

test("M1 flow on the prod stack", async ({ page, browser }) => {
  const api = await request.newContext({ baseURL: BASE_URL, ignoreHTTPSErrors: true })
  const client = await browser.newContext({ baseURL: BASE_URL, ignoreHTTPSErrors: true })
  const clientPage = await client.newPage()
  let activationLink = ""
  let staleSession: APIRequestContext | undefined

  await test.step("1. empty instance: the first godmode closes /setup", async () => {
    // The UI language comes from localStorage (default vi). Godmode works in English.
    await page.addInitScript(() => window.localStorage.setItem("kinet_language", "en"))
    await page.goto("/")
    await expect(page).toHaveURL(/\/setup$/)

    // Every stylesheet the page links must load, and the primary button must be styled.
    const sheets = await page
      .locator('link[rel="stylesheet"]')
      .evaluateAll((links) => links.map((link) => (link as HTMLLinkElement).href))
    expect(sheets.length).toBeGreaterThan(0)
    for (const href of sheets) {
      const res = await page.request.get(href)
      expect(res.status(), href).toBe(200)
      expect(res.headers()["content-type"], href).toContain("text/css")
    }
    await expect(page.getByRole("button", { name: "Create account", exact: true })).not.toHaveCSS(
      "background-color",
      "rgba(0, 0, 0, 0)",
    )

    await page.getByLabel("Name", { exact: true }).fill(GOD.name)
    await page.getByLabel("Email", { exact: true }).fill(GOD.email)
    await page.getByLabel("Password", { exact: true }).fill(GOD.password)
    await page.getByLabel("Setup token", { exact: true }).fill(SETUP_TOKEN)
    await page.getByLabel("Language", { exact: true }).click()
    await page.getByRole("option", { name: "English", exact: true }).click()
    await page.getByRole("button", { name: "Create account", exact: true }).click()
    await expect(page).toHaveURL(/\/$/)

    await page.goto("/setup")
    await expect(page.getByRole("button", { name: "Create account", exact: true })).toHaveCount(0)
    expect(await (await api.get("/api/v1/setup")).json()).toMatchObject({ closed: true })
  })

  await test.step("2. godmode saves SMTP mailpit:1025 without TLS; the test mail arrives", async () => {
    await page.goto("/god/email")
    await page.getByLabel("Host", { exact: true }).fill("mailpit")
    await page.getByLabel("Port", { exact: true }).fill("1025")
    await page.getByLabel("From address", { exact: true }).fill("noreply@example.com")
    await page.getByLabel("From name", { exact: true }).fill("Kinet E2E")
    await page.getByRole("switch", { name: "Use TLS", exact: true }).setChecked(false)
    await page.getByRole("button", { name: "Save changes", exact: true }).first().click()
    await expect(page.getByText("SMTP settings saved.")).toBeVisible()

    await page.getByLabel("Recipient", { exact: true }).fill(GOD.email)
    await page.getByRole("button", { name: "Send test", exact: true }).click()
    await expect(page.getByText("Test email sent.")).toBeVisible()
    await expect
      .poll(async () => (await findMail(api, "Kinet SMTP test", GOD.email)) !== undefined, {
        timeout: MAIL_TIMEOUT,
        intervals: [1_000],
      })
      .toBe(true)
  })

  await test.step("3. godmode creates a workspace, two projects and a project-only role", async () => {
    await page.goto("/god/workspaces")
    await page.getByRole("button", { name: "Create workspace", exact: true }).first().click()
    await page.getByLabel("Workspace name", { exact: true }).fill(WORKSPACE.name)
    await page.getByLabel("Slug", { exact: true }).fill(WORKSPACE.slug)
    await page.getByRole("button", { name: "Create workspace", exact: true }).click()
    // Creating a workspace opens it, with a toast.
    await page.waitForURL(`**/w/${WORKSPACE.slug}`)
    await expect(page.getByText(`Workspace ${WORKSPACE.name} created`)).toBeVisible()

    for (const project of [PROJECT_A, PROJECT_B]) {
      // The header opener is the only one on an empty list; once the form opens, its submit is the only match.
      await page.getByRole("button", { name: "Create project", exact: true }).first().click()
      await page.getByLabel("Project name", { exact: true }).fill(project.name)
      await page.getByLabel("Project key", { exact: true }).fill(project.key)
      await page.getByRole("button", { name: "Create project", exact: true }).click()
      await expect(page.getByText(project.name, { exact: true })).toBeVisible()
    }

    await page.goto(`/w/${WORKSPACE.slug}/roles`)
    await page.getByRole("button", { name: "Create role", exact: true }).click()
    await page.getByLabel("Role name", { exact: true }).fill(ROLE_NAME)
    await page.getByRole("dialog").getByRole("button", { name: "Create role", exact: true }).click()
    await page.getByRole("checkbox", { name: "Project: Read", exact: true }).check()
    await page.getByRole("button", { name: "Save", exact: true }).click()
    await expect(page.getByRole("checkbox", { name: "Project: Read", exact: true })).toBeChecked()
  })

  await test.step("4. invite with a project-A override; the mail arrives in the chosen language", async () => {
    await page.goto(`/w/${WORKSPACE.slug}/members`)
    await page.getByRole("button", { name: "Invite member", exact: true }).click()
    const dialog = page.getByRole("dialog")
    await dialog.getByLabel("Email", { exact: true }).fill(CLIENT.email)
    await dialog.getByLabel("Name", { exact: true }).fill(CLIENT.name)
    await dialog.getByLabel("Email language", { exact: true }).click()
    await page.getByRole("option", { name: "English", exact: true }).click()
    await expect(dialog.getByLabel(new RegExp(PROJECT_A.key))).toBeInViewport()
    await dialog.getByLabel(new RegExp(PROJECT_A.key)).click()
    await page.getByRole("option", { name: ROLE_NAME, exact: true }).click()
    await dialog.getByRole("button", { name: "Invite member", exact: true }).click()
    await expect(page.getByText(`${CLIENT.name} was invited.`)).toBeVisible()

    activationLink = await mailLink(api, "You are invited to E2E Workspace", CLIENT.email, "activate")
    expect(activationLink).toContain("/activate#token=")
  })

  await test.step("5. client activates in a new context; sees project A only; B and unknown URLs look the same", async () => {
    // The activation page drops the #token fragment after mounting, so a reload
    // would lose it: set the language on the same origin first, then open the link.
    await clientPage.goto("/login")
    await clientPage.evaluate(() => window.localStorage.setItem("kinet_language", "en"))
    await clientPage.goto(activationLink)
    await clientPage.getByLabel("Name", { exact: true }).fill(CLIENT.name)
    await clientPage.getByLabel("Password", { exact: true }).fill(CLIENT.password)
    await clientPage.getByLabel("Repeat the password", { exact: true }).fill(CLIENT.password)
    await clientPage.getByRole("button", { name: "Activate", exact: true }).click()
    // Home forwards to the first workspace at once, so "/" itself is only passed through.
    await expect(clientPage).toHaveURL(new RegExp(`/w/${WORKSPACE.slug}$`))

    // A second session for the reset check: a reset must end it.
    staleSession = await request.newContext({ baseURL: BASE_URL, ignoreHTTPSErrors: true })
    const login = await staleSession.post("/api/v1/auth/login", {
      headers: { origin: BASE_URL },
      data: { email: CLIENT.email, password: CLIENT.password },
    })
    expect(login.ok()).toBe(true)

    await clientPage.goto(`/w/${WORKSPACE.slug}`)
    await expect(clientPage.getByText(PROJECT_A.name, { exact: true })).toBeVisible()
    await expect(clientPage.getByText(PROJECT_B.name, { exact: true })).toHaveCount(0)

    for (const path of [
      `/w/${WORKSPACE.slug}/p/${PROJECT_B.key}/settings`,
      `/w/${WORKSPACE.slug}/p/NOPE/settings`,
    ]) {
      await clientPage.goto(path)
      await expect(clientPage.getByText(NOT_FOUND_TITLE, { exact: true })).toBeVisible()
    }

    await clientPage.goto(`/w/${WORKSPACE.slug}`)
    for (const label of ["Members", "Roles", "Audit log", "Workspace settings", "Godmode"]) {
      await expect(clientPage.getByText(label, { exact: true })).toHaveCount(0)
    }

    const listed = await client.request.get(`/api/v1/workspaces/${WORKSPACE.slug}/projects`)
    expect(listed.ok()).toBe(true)
    const body = JSON.stringify(await listed.json())
    expect(body).toContain(PROJECT_A.key)
    expect(body).not.toContain(PROJECT_B.key)
  })

  await test.step("6. client switches vi and en; <html lang> follows and a reload keeps it", async () => {
    await clientPage.goto("/account")
    await expect(clientPage.getByRole("heading", { name: "Profile", exact: true })).toBeVisible()

    await switchLanguage(clientPage, "Tiếng Việt")
    await expect(clientPage.locator("html")).toHaveAttribute("lang", "vi")
    await expect(clientPage.getByRole("heading", { name: "Hồ sơ", exact: true })).toBeVisible()
    await clientPage.reload()
    await expect(clientPage.locator("html")).toHaveAttribute("lang", "vi")
    await expect(clientPage.getByRole("heading", { name: "Hồ sơ", exact: true })).toBeVisible()

    await switchLanguage(clientPage, "English")
    await expect(clientPage.locator("html")).toHaveAttribute("lang", "en")
    await clientPage.reload()
    await expect(clientPage.locator("html")).toHaveAttribute("lang", "en")
    await expect(clientPage.getByRole("heading", { name: "Profile", exact: true })).toBeVisible()

    // Leave the client in Vietnamese: the reset mail in step 7 must follow it.
    await switchLanguage(clientPage, "Tiếng Việt")
    await expect(clientPage.locator("html")).toHaveAttribute("lang", "vi")
  })

  await test.step("7. forgot password: the reset mail is in the client's language and the old session ends", async () => {
    await clientPage.getByRole("button", { name: new RegExp(CLIENT.name) }).click()
    await clientPage.getByRole("menuitem", { name: "Đăng xuất", exact: true }).click()
    await expect(clientPage).toHaveURL(/\/login$/)

    await clientPage.getByRole("button", { name: "Quên mật khẩu?", exact: true }).click()
    // Both pages have an Email field: wait, or the login one gets filled instead.
    await expect(clientPage.getByRole("button", { name: "Gửi liên kết", exact: true })).toBeVisible()
    await clientPage.getByLabel("Email", { exact: true }).fill(CLIENT.email)
    await clientPage.getByRole("button", { name: "Gửi liên kết", exact: true }).click()
    await expect(clientPage.getByText("Đã gửi yêu cầu", { exact: true })).toBeVisible()

    const resetLink = await mailLink(api, "Đặt lại mật khẩu Kinet", CLIENT.email, "reset")
    await clientPage.goto(resetLink)
    await clientPage.getByLabel("Mật khẩu mới", { exact: true }).fill(CLIENT.newPassword)
    await clientPage.getByLabel("Nhập lại mật khẩu mới", { exact: true }).fill(CLIENT.newPassword)
    await clientPage.getByRole("button", { name: "Đặt lại mật khẩu", exact: true }).click()
    await expect(clientPage.getByText("Đã đặt lại mật khẩu", { exact: true })).toBeVisible()

    const stale = await staleSession!.get("/api/v1/me")
    expect(stale.status()).toBe(401)

    await clientPage.goto("/login")
    await clientPage.getByLabel("Email", { exact: true }).fill(CLIENT.email)
    await clientPage.getByLabel("Mật khẩu", { exact: true }).fill(CLIENT.newPassword)
    await clientPage.getByRole("button", { name: "Đăng nhập", exact: true }).click()
    await expect(clientPage).not.toHaveURL(/\/login/)
    await expect(clientPage.getByRole("button", { name: new RegExp(CLIENT.name) })).toBeVisible()
  })

  await test.step("8. godmode disables the client: the session ends and sign-in is refused", async () => {
    await page.goto("/god/users")
    await page.getByRole("button", { name: `Actions for ${CLIENT.name}`, exact: true }).click()
    await page.getByRole("menuitem", { name: "Disable", exact: true }).click()
    await page.getByRole("alertdialog").getByRole("button", { name: "Disable", exact: true }).click()
    await expect(page.getByText(`${CLIENT.name} was disabled.`)).toBeVisible()

    const me = await client.request.get("/api/v1/me")
    expect(me.status()).toBe(401)

    await clientPage.goto("/account")
    await expect(clientPage).toHaveURL(/\/login/)

    await clientPage.getByLabel("Email", { exact: true }).fill(CLIENT.email)
    await clientPage.getByLabel("Mật khẩu", { exact: true }).fill(CLIENT.newPassword)
    await clientPage.getByRole("button", { name: "Đăng nhập", exact: true }).click()
    await expect(clientPage.getByText(/không đúng/)).toBeVisible()
    await expect(clientPage).toHaveURL(/\/login/)
  })

  await test.step("9. workspace audit shows the changes and the CSV starts with a UTF-8 BOM", async () => {
    await page.goto(`/w/${WORKSPACE.slug}/audit`)
    await expect(page.getByText("Invite member", { exact: true }).first()).toBeVisible()
    await expect(page.getByText("Create project", { exact: true }).first()).toBeVisible()

    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: "Export CSV", exact: true }).click(),
    ])
    expect(download.suggestedFilename()).toMatch(/\.csv$/)
    const bytes = await readFile((await download.path())!)
    expect([...bytes.subarray(0, 3)]).toEqual([0xef, 0xbb, 0xbf])
  })

  await staleSession?.dispose()
  await client.close()
  await api.dispose()
})
