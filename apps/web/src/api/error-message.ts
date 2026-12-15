import type { TFunction } from "i18next"

import { ApiError } from "@/api/client"

// Dịch lỗi theo `code` do API trả về; API không trả câu chữ.
export function apiErrorMessage(error: unknown, t: TFunction): string {
  if (error instanceof ApiError) {
    return t(`errors.${error.code}`, { defaultValue: t("errors.UNKNOWN") })
  }
  return t("errors.NETWORK")
}
