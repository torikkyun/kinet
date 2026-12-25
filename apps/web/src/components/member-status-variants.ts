import type { WorkspaceMember } from "@/api/endpoints/members";

// Active members are plain text, so only the attention states get a badge.
export const statusVariants: Record<
  Exclude<WorkspaceMember["status"], "active">,
  "outline" | "destructive"
> = {
  invited: "outline",
  disabled: "destructive",
};
