import { api } from "@/api/client"
import type { components } from "@/api/schema.gen"

export type InstanceSettings = components["schemas"]["InstanceSettingsRead"]
export type InstanceSettingsUpdate = components["schemas"]["InstanceSettingsUpdate"]

export function getInstanceSettings(): Promise<InstanceSettings> {
  return api<InstanceSettings>("/instance/settings")
}

export function updateInstanceSettings(
  input: InstanceSettingsUpdate,
): Promise<InstanceSettings> {
  return api<InstanceSettings>("/instance/settings", {
    method: "PATCH",
    body: JSON.stringify(input),
  })
}
