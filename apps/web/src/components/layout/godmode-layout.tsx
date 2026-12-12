import { Link, Outlet } from "@tanstack/react-router"
import { SearchXIcon } from "lucide-react"
import { useTranslation } from "react-i18next"

import { Button } from "@/components/ui/button"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import { useMe } from "@/hooks/use-me"

export function GodmodeLayout() {
  const { t } = useTranslation()
  const me = useMe()

  if (!me.data?.is_godmode) {
    return (
      <Empty className="flex-1">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <SearchXIcon />
          </EmptyMedia>
          <EmptyTitle>{t("notFound.title")}</EmptyTitle>
          <EmptyDescription>{t("notFound.description")}</EmptyDescription>
        </EmptyHeader>
        <EmptyContent>
          <Button variant="outline" nativeButton={false} render={<Link to="/" />}>
            {t("notFound.backHome")}
          </Button>
        </EmptyContent>
      </Empty>
    )
  }

  return <Outlet />
}
