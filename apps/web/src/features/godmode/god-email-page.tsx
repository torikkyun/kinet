import { useTranslation } from "react-i18next"

import { PageHeader } from "@/components/page-header"

import { FailedEmailsSection } from "./failed-emails-section"
import { SmtpSettingsSection } from "./smtp-settings-section"

// The page is the frame for the email sections: SMTP settings, failed
// emails and templates in later milestones.
export function GodEmailPage() {
  const { t } = useTranslation()

  return (
    <div className="flex min-w-0 flex-col gap-6">
      <PageHeader
        title={t("godNav.email")}
        description={t("godEmail.description")}
      />
      <SmtpSettingsSection />
      <FailedEmailsSection />
    </div>
  )
}
