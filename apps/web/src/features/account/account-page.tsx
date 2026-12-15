import { useTranslation } from "react-i18next"

import { PageHeader } from "@/components/page-header"
import { Skeleton } from "@/components/ui/skeleton"
import { useMe } from "@/hooks/use-me"
import { PasswordForm } from "@/features/account/components/password-form"
import { ProfileForm } from "@/features/account/components/profile-form"

export function AccountPage() {
  const { t } = useTranslation()
  const me = useMe()

  if (me.isPending) {
    return (
      <div className="flex flex-col gap-6">
        <Skeleton className="h-14 w-72" />
        <div className="grid gap-6 lg:grid-cols-2">
          <Skeleton className="h-80" />
          <Skeleton className="h-96" />
        </div>
      </div>
    )
  }

  if (!me.data) return null

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t("account.title")} description={t("account.description")} />
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <ProfileForm me={me.data} />
        <PasswordForm email={me.data.email} />
      </div>
    </div>
  )
}
