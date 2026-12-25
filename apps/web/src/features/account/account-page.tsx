import { useTranslation } from "react-i18next"

import { PageHeader } from "@/components/page-header"
import { useMe } from "@/hooks/use-me"
import { PasswordForm } from "@/features/account/components/password-form"
import { ProfileForm } from "@/features/account/components/profile-form"
import { PageLoading } from "@/components/page-loading"

export function AccountPage() {
  const { t } = useTranslation()
  const me = useMe()

  if (me.isPending) return <PageLoading title={t("account.title")} />

  if (!me.data) return null

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t("account.title")} />
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <ProfileForm me={me.data} />
        <PasswordForm email={me.data.email} />
      </div>
    </div>
  )
}
