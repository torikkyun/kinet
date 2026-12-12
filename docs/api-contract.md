# API contract

Quy ước chung giữa backend và frontend. Nguồn sự thật của schema là Pydantic → `docs/openapi.json`
(sinh bằng `make contract`, commit vào repo). FE dùng type sinh ở `apps/web/src/api/schema.gen.ts`.
File này giữ quy ước, mã lỗi và luật nghiệp vụ mà OpenAPI không diễn tả được.

## Quy ước

- REST JSON UTF-8, tiền tố `/api/v1`. Đường dẫn lồng theo phạm vi:
  `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}`.
- Field JSON `snake_case`. ID là UUIDv7 dạng chuỗi. Work item định danh bằng key (`KIN-12`) trên URL.
- Ngày không giờ `YYYY-MM-DD`. Thời điểm ISO 8601 UTC.
- `PATCH` chỉ đổi field được gửi; field vắng mặt giữ nguyên, `null` là xóa giá trị.
- Mọi list phân trang cursor: `?cursor=&limit=` (mặc định 50, tối đa 200) →
  `{"items": [...], "next_cursor": "..." | null}`. Cursor là chuỗi đục, FE trả nguyên giá trị.
- Mọi response có header `X-Request-Id`.
- Tài nguyên trả kèm `can`: các boolean server tính, FE chỉ đọc, không suy quyền.

## Auth

- Session lưu DB, cookie `kinet_session` (httpOnly, SameSite=Lax, Secure ở prod theo `COOKIE_SECURE`).
- FE gọi với `credentials: "include"`. Prod một origin qua Caddy (`/` web, `/api` API).
- Mutation kiểm header `Origin` thuộc `PUBLIC_URL` hoặc `CORS_ORIGINS`; sai hoặc thiếu → `403 ORIGIN_FORBIDDEN`.
- Thiếu hoặc hết session → `401 UNAUTHENTICATED`. Login sai luôn là `401 INVALID_CREDENTIALS` để FE
  không nhầm với hết phiên (K14).

## `can`

Mọi giá trị là boolean. Workspace hoặc project đã archive thì các khóa ghi là `false`, trừ khóa của
thao tác vẫn được phép (unarchive, thu hồi membership).

| Tài nguyên | Khóa |
| --- | --- |
| Workspace (kể cả trong list) | `read`, `update`, `archive`, `create_project`, `read_members`, `create_member`, `read_roles`, `manage_roles`, `read_audit` |
| Project (kể cả trong list) | `update`, `archive`, `read_members`, `update_members`, `read_audit` |
| Member workspace | `update`, `delete`, `resend_invite` |
| Override project | `update`, `delete` |
| Role | `update`, `delete`, `clone` |

Ví dụ workspace: `{"read": true, "update": false, "archive": false, "create_project": false,
"read_members": true, "create_member": false, "read_roles": true, "manage_roles": false,
"read_audit": false}`.

## Lỗi

```json
{"error": {"code": "WORK_ITEM_FIELD_FORBIDDEN", "params": {"fields": ["assignee"]}, "request_id": "..."}}
```

- API không trả câu chữ. FE dịch `code` theo locale của user.
- `404 NOT_FOUND` dùng chung cho "không tồn tại" và "không có quyền read". Không được phân biệt.
- `403 FORBIDDEN` chỉ khi user đọc được tài nguyên nhưng không được thao tác.

| Status | code | Khi nào |
| --- | --- | --- |
| 400 | `BAD_REQUEST` | Request sai dạng mà không thuộc lỗi khác |
| 400 | `TOKEN_INVALID` | Token kích hoạt/reset sai, hết hạn, đã dùng, đã hủy hoặc user không còn `invited` |
| 401 | `UNAUTHENTICATED` | Thiếu, sai hoặc hết session |
| 401 | `INVALID_CREDENTIALS` | Login sai password, user invited hoặc disabled |
| 403 | `FORBIDDEN` | Đọc được nhưng không được thao tác |
| 403 | `ORIGIN_FORBIDDEN` | Mutation từ origin không cho phép |
| 403 | `SETUP_TOKEN_INVALID` | `/setup` có `SETUP_TOKEN` nhưng token gửi lên sai |
| 403 | `SELF_MODIFY_FORBIDDEN` | Tự đổi role, tự thu hồi membership, tự disable hoặc tự thu cờ godmode |
| 403 | `ESCALATION_FORBIDDEN` | Gán/đổi/thu hồi role vượt quyền người thao tác (spec dự án 4.5) |
| 404 | `NOT_FOUND` | Không tồn tại hoặc không có quyền read |
| 405 | `METHOD_NOT_ALLOWED` | Sai method; có header `Allow` |
| 409 | `CONFLICT` | Vi phạm luật nghiệp vụ chung (module thêm code riêng) |
| 409 | `SETUP_CLOSED` | Instance đã có user, `/setup` đóng |
| 409 | `LAST_GODMODE` | Thao tác làm mất godmode active cuối cùng |
| 409 | `ALREADY_MEMBER` | Email đã là member của workspace |
| 409 | `EMAIL_TAKEN` | Email đã thuộc user khác |
| 409 | `SLUG_TAKEN` | Slug workspace đã dùng |
| 409 | `PROJECT_KEY_TAKEN` | Key project đã dùng trong workspace |
| 409 | `ROLE_NAME_TAKEN` | Tên role đã dùng trong workspace (không phân biệt hoa thường) |
| 409 | `ROLE_IN_USE` | Xóa role đang được gán |
| 409 | `ARCHIVED` | Ghi vào workspace/project đã archive |
| 409 | `SMTP_NOT_CONFIGURED` | Cần gửi email nhưng chưa cấu hình SMTP |
| 422 | `VALIDATION_FAILED` | Input sai; `params.errors: [{"loc": [...], "type": "..."}]` |
| 422 | `GRANT_INVALID` | Grant không có trong catalog (resource, action, scope, fieldGroups) |
| 422 | `TEMPLATE_VARIABLE_UNKNOWN` | Template dùng biến không có trong danh sách cho phép |
| 429 | `LOGIN_THROTTLED` | Vượt ngưỡng đăng nhập sai |
| 501 | `NOT_IMPLEMENTED` | Route stub của contract chưa có service |
| 502 | `SMTP_SEND_FAILED` | SMTP provider báo lỗi khi gửi thử |
| 500 | `INTERNAL_ERROR` | Lỗi không lường trước |

Module thêm code mới vào bảng này và enum `ErrorCode` (`apps/api/src/core/errors.py`) trong cùng
commit contract.

## Khai báo quyền trên route

| Khai báo | Nghĩa |
| --- | --- |
| `Public` | Không cần đăng nhập |
| `Authenticated` | Có session hợp lệ của user active |
| `WorkspaceMember` | Có membership trong workspace trên URL (kể cả role trống), hoặc godmode. Không có → 404 |
| `Can(resource, action)` | Theo spec dự án 4.4 |
| `Godmode` | Không phải godmode → 404; riêng sửa role trả 403 nếu họ có `role:read` |

`Can` xử lý theo thứ tự: chưa đăng nhập → 401; không đọc được tài nguyên → 404; đọc được nhưng thiếu
quyền → 403; đã archive mà ghi → 409 `ARCHIVED`.

## Endpoint

| Method | Path | Quyền | Mô tả |
| --- | --- | --- | --- |
| GET | `/api/v1/health` | Public | `200 {"status": "ok"}` khi DB trả lời, `503` khi không |
| GET | `/api/v1/setup` | Public | Instance đã đóng thiết lập chưa |
| POST | `/api/v1/setup` | Public | Tạo godmode đầu tiên; `201`, đóng thiết lập |
| POST | `/api/v1/auth/login` | Public | `200` + cookie session |
| POST | `/api/v1/auth/forgot-password` | Public | Luôn `204` |
| POST | `/api/v1/auth/reset-password` | Public | `204` |
| POST | `/api/v1/auth/activate` | Public | `200` + cookie session |
| POST | `/api/v1/auth/logout` | Authenticated | `204` |
| GET | `/api/v1/me` | Authenticated | Hồ sơ + `is_godmode` |
| PATCH | `/api/v1/me` | Authenticated | Đổi tên, locale |
| POST | `/api/v1/me/password` | Authenticated | `204`, hủy session khác |
| GET | `/api/v1/users` | Godmode | Danh sách user |
| PATCH | `/api/v1/users/{user_id}` | Godmode | Đúng một trong email, disabled, is_godmode |
| GET | `/api/v1/instance/settings` | Godmode | Timezone |
| PATCH | `/api/v1/instance/settings` | Godmode | Timezone (IANA) |
| GET | `/api/v1/instance/smtp` | Godmode | Không trả password, chỉ `has_password` |
| PUT | `/api/v1/instance/smtp` | Godmode | Đặt cấu hình SMTP |
| POST | `/api/v1/instance/smtp/test` | Godmode | Gửi thử đồng bộ, `204` |
| GET | `/api/v1/instance/failed-emails` | Godmode | Email lỗi trong outbox |
| POST | `/api/v1/instance/failed-emails/{id}/retry` | Godmode | `202`, gửi lại tay |
| GET | `/api/v1/instance/email-templates` | Godmode | Template `invite`/`password_reset` × `vi`/`en` |
| PUT | `/api/v1/instance/email-templates/{key}/{locale}` | Godmode | Sửa subject/body |
| POST | `/api/v1/instance/email-templates/{key}/{locale}/preview` | Godmode | Render với dữ liệu mẫu |
| GET | `/api/v1/workspaces` | Authenticated | Lọc theo membership; godmode thấy mọi workspace |
| POST | `/api/v1/workspaces` | Godmode | `201`, seed 4 role |
| GET | `/api/v1/workspaces/{workspace_slug}` | workspace:read | Kèm `can` |
| PATCH | `/api/v1/workspaces/{workspace_slug}` | workspace:update | Chỉ đổi tên |
| POST | `/api/v1/workspaces/{workspace_slug}/archive` | Godmode | Archive |
| POST | `/api/v1/workspaces/{workspace_slug}/unarchive` | Godmode | Unarchive |
| GET | `/api/v1/workspaces/{workspace_slug}/projects` | WorkspaceMember | Lọc theo project:read |
| POST | `/api/v1/workspaces/{workspace_slug}/projects` | project:create | `201` |
| GET | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}` | project:read | Kèm `can` |
| PATCH | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}` | project:update | Key bất biến |
| POST | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/archive` | project:delete | Archive |
| POST | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/unarchive` | project:delete | Unarchive |
| GET | `/api/v1/workspaces/{workspace_slug}/members` | member:read | Kèm role, override, trạng thái, `can` |
| POST | `/api/v1/workspaces/{workspace_slug}/members` | member:create | `201`, mời hoặc thêm ngay |
| PATCH | `/api/v1/workspaces/{workspace_slug}/members/{user_id}` | member:update | Đổi role workspace (null được) |
| DELETE | `/api/v1/workspaces/{workspace_slug}/members/{user_id}` | member:delete | Thu hồi membership, `204` |
| POST | `/api/v1/workspaces/{workspace_slug}/members/{user_id}/resend-invite` | member:create | `202`, token mới |
| GET | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members` | member:read | Danh sách override |
| PUT | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members/{user_id}` | member:update | Role bắt buộc |
| DELETE | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members/{user_id}` | member:delete | Gỡ override, `204` |
| GET | `/api/v1/workspaces/{workspace_slug}/roles` | role:read | Kèm grant và `can` |
| POST | `/api/v1/workspaces/{workspace_slug}/roles` | Godmode | `201` |
| PATCH | `/api/v1/workspaces/{workspace_slug}/roles/{role_id}` | Godmode | Đổi tên, mô tả |
| DELETE | `/api/v1/workspaces/{workspace_slug}/roles/{role_id}` | Godmode | `204`; đang gán → `ROLE_IN_USE` |
| PUT | `/api/v1/workspaces/{workspace_slug}/roles/{role_id}/grants` | Godmode | Thay cả bộ grant |
| POST | `/api/v1/workspaces/{workspace_slug}/roles/{role_id}/clone` | Godmode | `201` |
| GET | `/api/v1/workspaces/{workspace_slug}/assignable-roles?project=` | WorkspaceMember | Lọc theo 4.5 |
| GET | `/api/v1/permission-catalog` | Authenticated | Catalog cho ma trận grant |
| GET | `/api/v1/workspaces/{workspace_slug}/audit-logs` | WorkspaceMember | Lọc theo spec dự án 5.3 |
| GET | `/api/v1/workspaces/{workspace_slug}/audit-logs.csv` | WorkspaceMember | Export CSV, cùng bộ lọc |
| GET | `/api/v1/audit-logs` | Godmode | Gồm cấp instance |
| GET | `/api/v1/audit-logs.csv` | Godmode | Export CSV, gồm cấp instance |

Route chuẩn bị contract trả `501 NOT_IMPLEMENTED` cho tới khi service của lát tương ứng thay thân hàm.
