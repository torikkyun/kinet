import { useTranslation } from "react-i18next"

import { PageHeader } from "@/components/page-header"
import { Skeleton } from "@/components/ui/skeleton"

// The title sits where it will be once data arrives. A title that comes from data
// (such as a project name) is a title-width placeholder until then.
export function PageLoading({ title, description }: { title?: string; description?: string }) {
  const { t } = useTranslation()
  return (
    <div className="flex min-w-0 flex-col gap-6" aria-busy="true">
      {title ? (
        <PageHeader title={title} description={description} />
      ) : (
        <div className="flex items-start">
          <Skeleton className="h-8 w-56" />
        </div>
      )}
      <Skeleton className="h-64 w-full" role="status" aria-label={t("common.loading")} />
    </div>
  )
}
