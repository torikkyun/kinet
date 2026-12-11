import { useTranslation } from "react-i18next"
import { LayoutDashboardIcon } from "lucide-react"

import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"

// TODO(M1): thay bằng trang chủ workspace (switcher + dữ liệu thật).
export function HomePage() {
  const { t } = useTranslation()

  return (
    <Empty className="flex-1">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <LayoutDashboardIcon />
        </EmptyMedia>
        <EmptyTitle>{t("home.title")}</EmptyTitle>
        <EmptyDescription>{t("home.description")}</EmptyDescription>
      </EmptyHeader>
    </Empty>
  )
}
