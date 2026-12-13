// Query key dùng chung; feature tự thêm key theo phạm vi của mình.
export const queryKeys = {
  me: ["me"] as const,
  setup: ["setup"] as const,
  workspaces: ["workspaces"] as const,
  workspace: (slug: string) => ["workspaces", slug] as const,
}
