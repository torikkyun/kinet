import { spawnSync } from "node:child_process"
import { join } from "node:path"
import { pathToFileURL } from "node:url"
import { describe, expect, it } from "vitest"

// vitest.config.ts pins TZ for the worker, and a running worker cannot change it. The
// negative-offset check therefore runs in a child Node process whose TZ is set at start.
// PST8PDT is a POSIX zone name, so it works on Windows and Linux alike.
describe("formatDate in a negative-offset time zone", () => {
  it("keeps a calendar date on its day and shows an instant in local time", () => {
    const modulePath = pathToFileURL(join(import.meta.dirname, "format-date.ts")).href
    const script = `import(${JSON.stringify(modulePath)}).then((m) => console.log(JSON.stringify([
      m.formatDate("2026-12-01", "vi"),
      m.formatDateTime("2026-12-01T03:00:00Z", "vi"),
    ])))`
    const result = spawnSync(process.execPath, ["--input-type=module", "-e", script], {
      env: { ...process.env, TZ: "PST8PDT" },
      encoding: "utf8",
    })

    expect(result.stderr).toBe("")
    expect(JSON.parse(result.stdout)).toEqual(["01/12/2026", "30/11/2026 19:00"])
  })
})
