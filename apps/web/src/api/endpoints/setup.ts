import { api } from "@/api/client"
import type { components } from "@/api/schema.gen"

export type SetupStatus = components["schemas"]["SetupStatus"]
export type SetupCreate = components["schemas"]["SetupCreate"]
export type SetupUser = components["schemas"]["MeRead"]

export function getSetupStatus() {
  return api<SetupStatus>("/setup")
}

export function createSetup(input: SetupCreate) {
  return api<SetupUser>("/setup", { method: "POST", body: JSON.stringify(input) })
}
