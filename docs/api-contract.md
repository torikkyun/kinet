# API contract

Quy ước chung giữa backend và frontend. Nguồn sự thật của schema là Pydantic → `docs/openapi.json`
(sinh bằng `make contract`, commit vào repo). FE dùng type sinh ở `apps/web/src/api/schema.gen.ts`.
File này giữ quy ước, mã lỗi và luật nghiệp vụ mà OpenAPI không diễn tả được.

## Quy ước

- REST JSON UTF-8, tiền tố `/api/v1`. Đường dẫn lồng theo phạm vi:
  `/api/v1/workspaces/{ws_slug}/projects/{project_key}/work-items/{item_key}`.
- Field JSON `snake_case`. ID là UUIDv7 dạng chuỗi. Work item định danh bằng key (`KIN-12`) trên URL.
- Ngày không giờ `YYYY-MM-DD`. Thời điểm ISO 8601 UTC.
- `PATCH` chỉ đổi field được gửi; field vắng mặt giữ nguyên, `null` là xóa giá trị.
- Mọi list phân trang cursor: `?cursor=&limit=` (mặc định 50, tối đa 200) →
  `{"items": [...], "next_cursor": "..." | null}`.
- Mọi response có header `X-Request-Id`.
- Tài nguyên trả kèm `can`: action user được làm trên nó, ví dụ
  `{"update": ["content", "state"], "delete": false}`. FE chỉ đọc `can`, không tự suy quyền.

## Auth

- Session lưu DB, cookie `kinet_session` (httpOnly, SameSite=Lax, Secure ở prod).
- FE gọi với `credentials: "include"`. Prod một origin qua Caddy (`/` web, `/api` API).
- Mutation kiểm header `Origin` thuộc danh sách cho phép; sai → `403 ORIGIN_FORBIDDEN`.
- Thiếu hoặc hết session → `401 UNAUTHENTICATED`.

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
| 401 | `UNAUTHENTICATED` | Thiếu, sai hoặc hết session |
| 403 | `FORBIDDEN` | Đọc được nhưng không được thao tác |
| 403 | `ORIGIN_FORBIDDEN` | Mutation từ origin không cho phép |
| 404 | `NOT_FOUND` | Không tồn tại hoặc không có quyền read |
| 405 | `METHOD_NOT_ALLOWED` | Sai method; có header `Allow` |
| 409 | `CONFLICT` | Vi phạm luật nghiệp vụ chung (module thêm code riêng) |
| 422 | `VALIDATION_FAILED` | Input sai; `params.errors: [{"loc": [...], "type": "..."}]` |
| 500 | `INTERNAL_ERROR` | Lỗi không lường trước |

Module thêm code mới vào bảng này và enum `ErrorCode` (`apps/api/src/core/errors.py`) trong cùng PR contract.

## Endpoint

| Method | Path | Quyền | Mô tả |
| --- | --- | --- | --- |
| GET | `/api/v1/health` | Public | `200 {"status": "ok"}` khi DB trả lời, `503` khi không |

Endpoint của từng module thêm theo plan module, qua PR contract (`apps/api/AGENTS.md`).
