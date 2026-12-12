import type { useNavigate } from "@tanstack/react-router"

type Navigate = ReturnType<typeof useNavigate>

// `redirect` là chuỗi nội bộ đã kiểm tra; route tree chỉ khai báo đường dẫn cố định.
export function goTo(navigate: Navigate, path: string) {
  void navigate({ to: path as never })
}
