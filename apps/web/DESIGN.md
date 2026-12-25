# DESIGN.md — Frontend

Giao diện demo/MVP dùng **shadcn/ui** và **ui-sdk**. Không tự dựng design system
riêng trong giai đoạn này.

## Bắt buộc

- **shadcn/ui**: nguồn component có style. Dùng component trong `src/components/ui`;
  thêm bằng `pnpm exec shadcn add <tên>`, không sửa tay.
- **Mặc định chỉ shadcn**: giao diện dùng component shadcn và biến thể có sẵn
  (variant/size/collapsible). Không tự dựng lại khối shadcn đã có: sidebar header,
  nav user, empty state, section label, confirm xoá. Không style chay bằng
  `div`/`span` khi đã có component tương ứng.
- **ui-sdk** (skill `.agents/skills/ui-sdk`): dùng khi shadcn chưa có component đó,
  **hoặc có nhưng không đáp ứng**: thiếu hành vi cần (tìm kiếm bất đồng bộ, chọn
  nhiều, cây, kéo thả, bảng có cột ghim…), phải chồng `className` hay code vá để
  chạy đúng, hoặc trải nghiệm bàn phím, focus kém. Ghi lý do chọn ui-sdk trong commit.
  Style bằng token shadcn để nhìn đồng bộ với phần còn lại. Import theo entry, đọc
  docs trong `node_modules/@ui-sdk/react/docs/`.
- Không tự viết lại keyboard, focus, ARIA hay popup đã có trong hai thư viện.
- Không lồng hai primitive tương tác cho cùng một control.

## Theme mặc định

Giữ theme shadcn mặc định cho demo/MVP:

- Preset `base-nova`, base `base` (Base UI), màu `neutral`, font Geist, radius `0.625rem`.
- Token trong `src/assets/styles/globals.css`; giữ `@layer ui-sdk;` ở đầu file.
- Không thêm token, màu, font, shadow hay gradient mới. Không đổi palette thương hiệu.
  Hai ngoại lệ:
  - **Màu label**: 8 màu khai báo ở một chỗ, chỉ dùng cho chấm tròn cạnh tên label. Tên luôn hiện, không phân biệt chỉ bằng màu.
  - **Token tương phản**: `--input`, `--ring` và `--sidebar-ring` chỉnh để viền control và vòng focus đạt 3:1. `--border` chỉ để ngăn cách, không cần 3:1.
  Giá trị hiện tại: sáng `--input` `oklch(0.64 0 0)`, `--ring` và `--sidebar-ring` `oklch(0.6 0 0)`; tối `--input` `oklch(0.57 0 0)`, `--ring` `oklch(0.556 0 0)`.
- Không import `@ui-sdk/core/web.css`; style bằng token shadcn + Tailwind.
- Kiểm tra cả light và dark. Sau MVP mới đổi theme bằng preset, không sửa lẻ.

## Quy tắc UI

- Dùng semantic token (`bg-background`, `text-muted-foreground`), không màu raw.
- Dùng variant/size có sẵn; `className` cho layout, không restyle component.
- Khoảng cách dùng `flex` + `gap-*`, không `space-x-*`/`space-y-*`.
- Kích thước bằng nhau dùng `size-*`; text dài dùng `truncate`.
- Form dùng `FieldGroup` + `Field`; lỗi dùng `data-invalid`/`aria-invalid`.
- Sidebar dùng `variant="floating"`, `collapsible="icon"`, `SidebarRail`, `tooltip`;
  user menu nằm trong `SidebarFooter` (không dùng context menu chuột phải).
- Loading dùng `Skeleton`; lỗi dùng `Alert`; rỗng dùng `Empty`; trạng thái cần chú ý dùng `Badge`.
- Dialog/Sheet luôn có title; control luôn có nhãn hoặc `aria-label`.
- Icon trong Button dùng `data-icon`, không tự set size.
- Chữ qua i18n (vi, en), không hardcode; chừa chỗ cho chuỗi tiếng Anh dài hơn.
- Bố cục responsive, không tràn ngang ở mobile.

## Kiểm bằng mắt

Test xanh chưa đủ. Trước khi báo xong, chụp màn hình màn vừa sửa với dữ liệu thật
(`make seed-demo`) và xem lại:

- Light và dark; màn rộng và hẹp (≤ 768px).
- Trạng thái: rỗng, đang tải, lỗi, chữ dài, danh sách dài.
- Tương tác: hover, focus bàn phím, cuộn ngang và dọc (cột ghim không để lộ nội
  dung bên dưới), rê chuột qua nhiều dòng (hiệu ứng đồng bộ, không nháy).
- Icon cùng cỡ với chữ đi kèm; không có chữ xuống dòng ngoài ý muốn.

## Accessibility

- Bàn phím dùng được toàn bộ luồng; focus thấy rõ.
- Chữ tương phản tối thiểu 4.5:1; viền control, focus ring tối thiểu 3:1.
- Tôn trọng `prefers-reduced-motion`; không animation trang trí khi không cần.

## Nên / Không nên

| Nên | Không nên |
|---|---|
| Component shadcn có sẵn | `div` tự style thay cho Card/Alert/Badge |
| Biến thể có sẵn (variant/size/collapsible) | Tự style logo, menu chuột phải, empty row |
| `Empty` cho danh sách rỗng | Dòng "không có dữ liệu" trong `Table` |
| `AlertDialog` cho hành động phá huỷ | Xoá dữ liệu ngay khi bấm |
| ui-sdk cho component shadcn chưa có hoặc không đáp ứng | Tự viết lại menu/dialog/select; vá shadcn bằng `className` chồng chéo |
| Semantic token | `bg-blue-500`, `text-emerald-600` |
| `gap-4` | `space-y-4` |
| `size-10` | `w-10 h-10` |
| `variant="outline"` | Override màu/typography bằng `className` |

## Phạm vi demo/MVP

- Ưu tiên đúng chức năng, nhất quán và truy cập được.
- Chưa làm thương hiệu riêng, illustration, animation cầu kỳ hay theme tùy chỉnh.
- Khi cần màn hình mới: lắp component shadcn/ui + ui-sdk, dùng token mặc định,
  không phát minh pattern mới.
