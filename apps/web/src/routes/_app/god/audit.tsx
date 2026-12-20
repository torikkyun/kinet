import { createFileRoute } from "@tanstack/react-router"

import { GodAuditPage } from "@/features/audit/god-audit-page"
import { validateGodAuditSearch } from "@/features/audit/audit-utils"

export const Route = createFileRoute("/_app/god/audit")({
  validateSearch: validateGodAuditSearch,
  component: GodAuditPage,
})
