import { createFileRoute } from "@tanstack/react-router"

import { AuditPage } from "@/features/audit/audit-page"
import { validateAuditSearch } from "@/features/audit/audit-utils"

export const Route = createFileRoute("/_app/w/$workspaceSlug/audit")({
  validateSearch: validateAuditSearch,
  component: AuditPage,
})
