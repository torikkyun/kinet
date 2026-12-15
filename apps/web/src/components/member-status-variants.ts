import type { WorkspaceMember } from "@/api/endpoints/members";

export const statusVariants: Record<
  WorkspaceMember["status"],
  "secondary" | "outline" | "destructive"
> = {
  active: "secondary",
  invited: "outline",
  disabled: "destructive",
};
