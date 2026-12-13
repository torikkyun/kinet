import type { useNavigate } from "@tanstack/react-router"

type Navigate = ReturnType<typeof useNavigate>

// `redirect` là chuỗi nội bộ đã kiểm tra; route tree chỉ khai báo đường dẫn cố định.
export function goTo(navigate: Navigate, path: string) {
  // R3: `replace` để Back không quay lại form đăng nhập cũ.
  void navigate({ to: path as never, replace: true })
}
