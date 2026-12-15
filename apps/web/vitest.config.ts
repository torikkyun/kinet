import { defineConfig } from "vitest/config"
import viteReact from "@vitejs/plugin-react"

// Date tests expect the team's timezone; CI runners use UTC.
process.env.TZ = "Asia/Ho_Chi_Minh"

export default defineConfig({
  plugins: [viteReact()],
  resolve: {
    tsconfigPaths: true,
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
    pool: "threads",
    restoreMocks: true,
  },
})
