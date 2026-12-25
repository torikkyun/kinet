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
- Mọi response, trừ preflight CORS, có header `X-Request-Id` và đúng một header
  `Cache-Control: no-store` (trừ khi route tự đặt giá trị khác). Request id do server sinh cho mỗi
  request; header `X-Request-Id` client gửi lên bị bỏ qua. Client đọc id từ response.
- Tài nguyên trả kèm `can`: các boolean server tính, FE chỉ đọc, không suy quyền.
- Ở prod, Caddy chặn body `/api` quá 512 KB bằng `413` trước khi tới API, nên response này không có JSON
  lỗi và không có `X-Request-Id`.
- Giới hạn đầu vào (vượt thì `422 VALIDATION_FAILED`, không ghi gì): mô tả project và role 10.000
  ký tự; body template email 50.000; SMTP `username` 320, `password` 1.000; `overrides` của lời mời
  200 phần tử. Tên người (`name`) không chứa ký tự điều khiển. Email tối đa 320 ký tự, không chứa
  `, ; : < > ( ) [ ] \ "` ở hai bên `@`, và không chứa chuỗi `=?`.
- Work item (M2): tiêu đề 1–255 ký tự, một dòng; mô tả Markdown tối đa 50.000 ký tự; state và label
  tên 1–50 ký tự, một dòng, không phân biệt hoa thường trong project; comment 1–20.000 ký tự, không chỉ
  gồm khoảng trắng; `label_ids` tối đa 50 và không trùng; `state_ids` khi xếp thứ tự 1–200 phần tử, không trùng;
  `estimate` 0–999.999,99 với tối đa 2 số lẻ. Gửi `null` cho `title`, `state_id`, `priority`, `label_ids`
  khi sửa item thì `422`.

## Auth

- Session lưu DB, cookie `kinet_session` (httpOnly, SameSite=Lax, Secure ở prod theo `COOKIE_SECURE`).
- FE gọi với `credentials: "include"`. Prod một origin qua Caddy (`/` web, `/api` API).
- Mutation kiểm header `Origin` thuộc `PUBLIC_URL` hoặc `CORS_ORIGINS`; sai hoặc thiếu → `403 ORIGIN_FORBIDDEN`.
- Thiếu hoặc hết session → `401 UNAUTHENTICATED`. Login sai luôn là `401 INVALID_CREDENTIALS` để FE
  không nhầm với hết phiên.
- Login giới hạn 5 lần sai / 15 phút theo email và IP, đồng thời giới hạn 100 lần sai / 15 phút theo
  IP trên mọi email (`429 LOGIN_THROTTLED`). IP `unknown` không tính vào giới hạn theo IP; giới hạn
  theo email vẫn áp dụng. Request login khóa advisory theo IP trong transaction trước khi đếm và ghi
  nhận lỗi để các request đồng thời không vượt ngưỡng.
- `POST /me/password` đếm password hiện tại sai trên cùng bộ đếm theo email và IP của login: sai đủ 5 lần
  thì `429 LOGIN_THROTTLED` kể cả khi password đúng; đổi thành công thì đặt lại bộ đếm.
- `POST /auth/forgot-password` xếp một job `password_reset` với email chuẩn hóa và trả `204`; request
  không tra user, nên câu trả lời không cho biết email có tồn tại hay không. Mỗi IP được tối đa 30
  request trong 15 phút, vượt thì `429 TOO_MANY_REQUESTS` và không xếp job. IP `unknown` không bị
  giới hạn. Bộ đếm này không tính vào giới hạn đăng nhập theo IP. Worker gửi tối đa một email mỗi
  user trong 5 phút, chỉ user `active` mới nhận, và bỏ job quá một giờ tuổi. Worker xử lý job
  `password_reset` sau mọi loại job khác.

## `can`

Mọi giá trị là boolean, trừ `work_item.update` là danh sách nhóm field (rỗng nghĩa là không sửa được
item này). Workspace hoặc project đã archive thì các khóa ghi là `false`, trừ khóa của thao tác vẫn
được phép (unarchive, thu hồi membership).

| Tài nguyên | Khóa |
| --- | --- |
| Workspace (kể cả trong list) | `read`, `update`, `archive`, `create_project`, `read_members`, `create_member`, `update_member`, `delete_member`, `read_roles`, `manage_roles`, `read_audit` |
| Project (kể cả trong list) | `update`, `archive`, `read_members`, `update_members`, `read_audit`, `read_work_items`, `create_work_item`, `assign_work_item`, `read_deleted_work_items`, `read_states`, `create_state`, `update_state`, `delete_state`, `read_labels`, `create_label`, `update_label`, `delete_label` |
| Work item (kể cả trong list) | `update` (danh sách nhóm field), `delete`, `comment` |
| Comment | `update`, `delete` |
| Member workspace | `update`, `delete`, `resend_invite` |
| Override project | `update`, `delete` |
| Role | `update`, `delete`, `clone` |

Ví dụ workspace: `{"read": true, "update": false, "archive": false, "create_project": false,
"read_members": true, "create_member": false, "update_member": false, "delete_member": false,
"read_roles": true, "manage_roles": false, "read_audit": false}`.

`update_member`, `delete_member` nói người gọi có grant đó ở workspace: false thì FE ẩn nút; true mà
`can` của member là false thì FE tắt nút và nêu lý do chung.

- `read_work_items`, `read_deleted_work_items`, `read_states`, `read_labels` không bị tắt khi archive.
  `read_work_items` và `read_deleted_work_items` là true khi có grant tương ứng ở bất kỳ scope nào; đây
  chỉ là gợi ý cho FE, quyết định trên từng item vẫn ở server.
- `assign_work_item` là true khi có `work_item:create`, hoặc `work_item:update` có nhóm `assignment`
  ở bất kỳ scope nào. Field_groups rỗng nghĩa là mọi nhóm.

- `MemberRead.projects` (một dòng mỗi project) **chỉ gồm project mà người gọi đọc được**
  (`project:read`). Mỗi dòng có `project_key`, `project_name`, `role_id`/`role_name` (role hiệu lực
  trong project, null được), `is_override`, `has_access` (role hiệu lực có `project:read`) và
  `can: OverrideCan`. Không có luật này thì danh sách member làm lộ tên project.
- `MemberRead.invite` chỉ có giá trị khi member đang `invited` **và** người gọi có `member:create` ở
  workspace. `status` là `sending` (gồm đang thử lại), `sent`, `failed`; kèm `sent_at`, `expires_at`
  (null được). Không có thông điệp lỗi SMTP. `invite: null` + `status: active|disabled` nghĩa là
  member được thêm ngay, không qua email. Member `invited` mà link kích hoạt đã bị hủy (disable rồi
  enable, hoặc mời lúc user đang disabled) cũng có `invite: null`; FE dựa vào `can.resend_invite` để
  hiện "cần gửi lại".
- Gửi lại cần `member:create` và `member:read`. `can.resend_invite` còn yêu cầu user đang
  `invited`, workspace chưa archive và SMTP đã cấu hình.
- `RoleRead` trả `workspace_member_count`, `override_count` (số override trong cả workspace) và
  `is_member_admin` (có grant `member:create/update/delete`).
- `AuditLogList.names` chỉ chứa ID **xuất hiện trong `items` của chính response đó** (người thực
  hiện, đối tượng, project và các `role_id` nằm trong `changes`), không phải bảng tra toàn cục. Khóa
  là ID trần: với `role_grant` dùng `role_id`, không dùng chuỗi ghép `role_id:resource:action`; có cả
  `workspace_id` để trang audit godmode hiện tên workspace.

## Lỗi

```json
{"error": {"code": "WORK_ITEM_FIELD_FORBIDDEN", "params": {"fields": ["assignee_id"]}, "request_id": "..."}}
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
| 403 | `WORK_ITEM_FIELD_FORBIDDEN` | Sửa item có field ngoài nhóm được phép; `params.fields` liệt kê field, không lưu gì |
| 403 | `SETUP_TOKEN_INVALID` | `/setup` có `SETUP_TOKEN` nhưng token gửi lên sai |
| 403 | `SELF_MODIFY_FORBIDDEN` | Người không phải godmode tự đổi role hoặc rời workspace; mọi người dùng bị cấm tự disable hoặc tự đổi cờ godmode |
| 403 | `ESCALATION_FORBIDDEN` | Gán/đổi/thu hồi role vượt quyền người thao tác |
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
| 409 | `STATE_NAME_TAKEN` | Tên state đã dùng trong project (không phân biệt hoa thường) |
| 409 | `LABEL_NAME_TAKEN` | Tên label đã dùng trong project (không phân biệt hoa thường) |
| 409 | `STATE_REQUIRED` | Xóa state làm project hết state nhóm `backlog`/`unstarted`, hoặc hết nhóm `completed` |
| 409 | `ASSIGNEE_INVALID` | Người nhận không có membership đang `active` trong workspace, hoặc không có `project:read`; cùng lỗi khi user không tồn tại |
| 409 | `WORK_ITEM_STRUCTURE_INVALID` | Quan hệ không hợp lệ: vòng `blocks`, quá 2 cấp, tự nối, trùng, cha cũ bị ẩn, con khi cha còn bị xóa. Không kèm chi tiết |
| 409 | `ARCHIVED` | Ghi vào workspace/project đã archive |
| 409 | `SMTP_NOT_CONFIGURED` | Cần gửi email nhưng chưa cấu hình SMTP |
| 422 | `VALIDATION_FAILED` | Input sai; `params.errors: [{"loc": [...], "type": "..."}]` |
| 422 | `GRANT_INVALID` | Grant không có trong catalog (resource, action, scope, fieldGroups) |
| 422 | `TEMPLATE_VARIABLE_UNKNOWN` | Template dùng biến không có trong danh sách cho phép |
| 429 | `LOGIN_THROTTLED` | Vượt ngưỡng đăng nhập sai, hoặc đổi password sai quá ngưỡng (dùng chung bộ đếm với login) |
| 429 | `RESEND_TOO_SOON` | Gửi lại lời mời khi lần gửi trước chưa tới 60 giây |
| 429 | `TOO_MANY_REQUESTS` | Vượt 30 request `forgot-password` mỗi IP trong 15 phút |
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
| `Can(resource, action)` | Có grant (resource, action). Cấp workspace xét role workspace; cấp project xét role override của project nếu có, ngược lại role workspace. Godmode luôn qua |
| `Can(…, any_scope=True)` | Chỉ đòi có grant (resource, action) ở scope nào đó. Dùng cho `work_item` và `comment`: service quyết định theo từng item, nên gate không được từ chối người có scope `own` hoặc `assigned` trước khi service xét |
| `Godmode` | Không phải godmode → 404; riêng sửa role trả 403 nếu họ có `role:read` |

`Can` xử lý theo thứ tự: chưa đăng nhập → 401; không đọc được tài nguyên → 404; đọc được nhưng thiếu
quyền → 403; đã archive mà ghi → 409 `ARCHIVED`.

Audit cấp project yêu cầu role hiệu lực đồng thời có `audit_log:read` và `project:read`.
Audit cấp workspace chỉ yêu cầu `audit_log:read` trên role workspace.

## Work item

- `item_key` là `KIN-12`: phần đầu phải là key của project, chữ hoa và số, không có số 0 ở đầu. Số có
  tối đa 9 chữ số (`KIN-999999999`); dài hơn là sai dạng: `404` trên URL, `422` trong `parent_key`.
  Sai dạng hoặc khác key project → `404`.
- Item đọc được khi có `work_item:read` với scope khớp (`all`; `own` = người tạo; `assigned` = đang giao
  cho người gọi). Ngoài ra trả `404`, giống item không tồn tại. Mọi thao tác trên item đều đòi đọc được
  item trước.
- Nhóm field khi sửa (`work_item:update`, `can.update`):

| Nhóm | Field |
| --- | --- |
| `content` | `title`, `description` |
| `state` | `state_id` |
| `schedule` | `start_date`, `due_date`, `estimate`, `priority` |
| `assignment` | `assignee_id` |
| `classification` | `label_ids` |
| `structure` | `parent_key`, và thêm/gỡ link |

  Mọi field **được gửi** (kể cả gửi giá trị cũ) phải thuộc nhóm được phép, nếu không thì
  `WORK_ITEM_FIELD_FORBIDDEN`.
- `assignee` trên item: `available: false` khi người đó bị vô hiệu, đã rời workspace, hoặc không mở được
  project. Tên vẫn hiện.
- `links[].type` nhìn từ item trên URL: `blocks` (item này chặn đích), `blocked_by` (đích chặn item này),
  `relates` (hai chiều). DB chỉ lưu `blocks` và `relates`; `blocked_by` là cách xem của `blocks` ngược chiều.
- `parent_key` là key của cha (`KIN-3`); tối đa 2 cấp. Chưa lưu được cha: `parent_key` khi tạo (khác `null`)
  hoặc có mặt trong `PATCH` (kể cả `null`) trả `501 NOT_IMPLEMENTED`, không lưu gì, cho tới lát cấu trúc (lát 4).
- Danh sách `GET .../work-items` nhận `state`, `category`, `priority`, `assignee` (UUID hoặc `none` = chưa
  giao, lặp được; giá trị khác → `422`), `assignee_unavailable`, `label`, `parent`, `q`. Tham số lặp:
  `?state=…&state=…`. `assignee` và `assignee_unavailable` cùng nói về người nhận, nên gửi cả hai thì
  ghép bằng HOẶC (item khớp một trong hai); các bộ lọc khác luôn ghép bằng VÀ.
- `label_ids` trùng nhau trong cùng một request (tạo hoặc sửa) → `422`, không lưu gì.
- `GET .../comments` trả `403` khi người gọi đọc được item nhưng thiếu `comment:read`: FE ẩn phần bình luận
  của item đó, không hiện lỗi.
- Audit `resource_type` mới của M2: `state`, `label`, `work_item`, `work_item_link`, `comment` (xem bảng
  dưới).

## Phân trang và lọc

- `GET /workspaces` và `GET /workspaces/{ws}/projects` nhận `include_archived` (mặc định `false`).
  Workspace/project đã archive bị ẩn khỏi danh sách mặc định; bật cờ để tìm lại và unarchive.
- Danh sách member, project member, role, audit, audit actor, user, template... theo quy ước cursor ở
  trên.

## Archive

Archive áp dụng cho workspace (godmode) và project (`project:delete`); unarchive cùng quyền với
archive. Archive đặt `archived_at`/`updated_at`, unarchive xóa `archived_at` và đặt `updated_at`;
mỗi thao tác đổi ghi đúng một audit `archive` hoặc `unarchive` với `changes.archived_at` dạng ISO.

| Tình huống | Kết quả |
| --- | --- |
| Archive workspace đang hoạt động | `200`, đặt `archived_at`/`updated_at`; một audit `archive` |
| Archive workspace đã archive | `409 ARCHIVED`, không ghi gì |
| Archive project đã archive, hoặc workspace của nó đã archive | `409 ARCHIVED`, không ghi gì |
| Unarchive workspace hoặc project đang archive | `200`, `archived_at = null`, đặt `updated_at`; một audit `unarchive` |
| Unarchive thứ không archive | `200`, trạng thái hiện tại, không audit, không đổi `updated_at` |
| Unarchive project trong workspace đã archive | `200`; `can.update` của project vẫn `false` |

Archive workspace không đổi `archived_at` của các project bên trong. Archived là chỉ đọc: mọi
mutation bên trong trả `409 ARCHIVED`, trừ unarchive và thu hồi membership.

## Role và grant

- `field_groups: []` nghĩa là **mọi nhóm field**. Gửi đủ 6 nhóm (`content`, `state`, `schedule`,
  `assignment`, `classification`, `structure`) được lưu thành `[]`; gửi rỗng cũng là mọi nhóm. FE
  không cho lưu khi người dùng chưa chọn nhóm nào.
- Clone nhận `name`; bỏ trống thì server đặt `"<tên gốc> (bản sao)"`, người tạo sửa lại được.
- Người không phải godmode không được tự đổi role hoặc tự thu hồi membership. Godmode được tự đổi
  role, đặt/gỡ override của mình và tự rời workspace.

## Member và override

- `GET /workspaces/{ws}/projects/{key}/members` (member:read ở project) gồm người có override ở
  project **hoặc** có role hiệu lực chứa `project:read`; không gồm member khác của workspace. Mỗi
  dòng có `user_id`, `email`, `name`, `status`, `project_key`, `role_id`/`role_name` là role hiệu
  lực (override nếu có, ngược lại role workspace), `is_override` và `can`.
- `PUT .../projects/{key}/members/{user_id}` cho người ngoài danh sách đó, khi người gọi không có
  `member:read` ở workspace, trả `404 NOT_FOUND` như tài nguyên không tồn tại.
- `PATCH`/`DELETE` thành viên workspace yêu cầu `member:read` ở workspace; `PUT`/`DELETE` override
  yêu cầu quyền này theo role hiệu lực ở project; thiếu quyền đọc tương ứng thì trả `404 NOT_FOUND`
  như tài nguyên không tồn tại trước khi xét quyền ghi, leo thang hoặc archive.

## SMTP

- `GET /instance/smtp` trả `null` khi instance chưa cấu hình SMTP.
- `PUT /instance/smtp`: `password` vắng mặt hoặc chuỗi rỗng giữ mật khẩu đã lưu;
  `password: null` xóa mật khẩu đã lưu. API không bao giờ trả mật khẩu, chỉ `has_password`.
- Khi đang có mật khẩu lưu, đổi `host` hoặc `port`, hoặc tắt `use_tls`, thì phải gửi lại `password`
  (chuỗi khác rỗng) hoặc `null` để xóa. Thiếu thì `422 VALIDATION_FAILED` với
  `params.errors: [{"loc": ["body", "password"], "type": "password_required"}]` và không ghi gì.

## Audit

Bộ lọc dùng chung cho `GET .../audit-logs` và `.csv`:

| Tham số | Ghi chú |
| --- | --- |
| `actor_id` | UUID người thực hiện; bản ghi `system` không có |
| `actor_type` | `user`, `system`, `agent`; dùng để lọc bản ghi `system` |
| `resource_type` | Một giá trị trong bảng `resource_type` dưới đây |
| `workspace` | Slug workspace; **chỉ route godmode `GET /audit-logs`** |
| `project` | Key project; route workspace tự biết workspace, route godmode bắt buộc kèm `workspace` (thiếu → 422) |
| `occurred_from`, `occurred_to` | Khoảng thời gian ISO 8601 |
| `request_id` | Mã request |
| `instance_only` | Chỉ route godmode `GET /audit-logs`; loại bản ghi gắn workspace/project |

`names` trong response chỉ chứa ID có mặt trong `items`, xem mục `can`.

- `request_count` trên mỗi bản ghi đếm số bản ghi cùng `request_id` **sau khi lọc quyền và bộ lọc
  đang bật**. Bản ghi không có `request_id` (vd. việc nền của worker) có `request_count` = 1, không
  gom chung với bản ghi khác.
- `limit` của audit đếm theo request, không theo bản ghi; `items` có thể dài hơn `limit`. Mọi bản ghi
  của một request trong trang được trả liền nhau và không bị chia sang trang khác.
- List sắp request mới nhất trước. Các bản ghi cùng một request là thay đổi cùng lúc; thứ tự giữa
  chúng không mang nghĩa thời gian, nên giao diện phải nói rõ điều đó.
- `GET .../audit-actors` liệt kê mọi người thực hiện có trong các bản ghi người gọi xem được, kể cả
  người đã bị thu hồi và `system`: `actor_type`, `actor_id` (null với `system`), `name`; phân trang
  cursor. Route workspace chỉ trong workspace đó; route godmode nhận thêm `workspace` (bỏ trống là
  mọi workspace).

### Export CSV

`GET .../audit-logs.csv` stream cùng bộ lọc và cùng luật quyền với danh sách, không phân trang.

- Cột, đúng thứ tự: `id, occurred_at, actor_type, actor_id, actor_name, workspace_id,
  workspace_name, project_id, project_name, action, resource_type, resource_id, resource_name,
  changes, request_id, ip, user_agent`.
- `occurred_at` là ISO 8601 UTC; `changes` là JSON (`ensure_ascii=False`); giá trị null là ô rỗng.
  `actor_name` của `system` là `System`. `resource_name` tra theo id cho `user`, membership,
  `workspace`, `project`, `role`; `role_grant` tra theo role id (phần trước `:`); còn lại rỗng.
- UTF-8 có BOM ở đầu file (Excel đọc đúng tiếng Việt), chỉ một BOM. Không có dòng nào thì file vẫn
  có dòng tiêu đề.
- Ô bắt đầu bằng `=`, `+`, `-`, `@`, tab, CR hoặc LF được thêm `'` phía trước để Excel không chạy
  công thức. Excel tiếng Việt tách cột bằng `;`, nên `=`, `+`, `-`, `@` đứng sau `;`, tab, CR hoặc LF
  (kể cả khi giữa có dấu cách hay `"`) cũng được thêm `'`. Áp dụng cho mọi ô, kể cả JSON trong
  `changes`, vì tên và user agent do người dùng kiểm soát.
- File đọc theo lô 500 dòng (keyset `occurred_at desc, id desc`), mỗi lô một kết nối ngắn: client tải
  chậm không giữ kết nối. Mỗi lô kiểm lại người gọi: user bị vô hiệu hóa/xóa hoặc `is_godmode` thay
  đổi giữa chừng thì lô sau raise và kết nối bị đứt; đăng xuất không cắt lần tải đang chạy (token
  session không kiểm lại). Role/grant bị thu hồi giữa chừng thì các lô sau không còn dòng nào. Lỗi ở
  lô sau (200 đã gửi) làm đứt kết nối: file tải về là file thiếu, không phải file đủ.
- Header: `Content-Type: text/csv; charset=utf-8`; `Content-Disposition: attachment;
  filename="audit-<slug>.csv"` (instance: `audit-instance.csv`); `Cache-Control: no-store`.

Quy ước ghi `audit_log.resource_type` / `resource_id` (bản ghi không sửa được, nên mọi lát phải ghi
cùng một dạng):

| resource_type | resource_id | workspace_id | project_id |
| --- | --- | --- | --- |
| user | user_id | null | null |
| workspace | workspace_id | có | null |
| project | project_id | có | có |
| role | role_id | có | null |
| role_grant | `role_id:resource:action` | có | null |
| workspace_membership | user_id | có | null |
| project_membership | user_id | có | có |
| instance_settings, smtp_settings | `1` | null | null |
| email_template | `key:locale` | null | null |
| state | state_id | có | có |
| label | label_id | có | có |
| work_item | work_item_id | có | có |
| work_item_link | `source_id:target_id:type` | có | có |
| comment | `work_item_id:comment_id` | có | có |

Bản ghi `create` và `delete` của role, state và label phải có `name` trong `changes` để màn hình audit
vẫn hiện được tên sau khi đối tượng bị xóa.

## Endpoint

| Method | Path | Quyền | Mô tả |
| --- | --- | --- | --- |
| GET | `/api/v1/health` | Public | `200 {"status": "ok"}` khi DB trả lời, `503` khi không |
| GET | `/api/v1/setup` | Public | Instance đã đóng thiết lập chưa |
| POST | `/api/v1/setup` | Public | Tạo godmode đầu tiên; `201`, đóng thiết lập |
| POST | `/api/v1/auth/login` | Public | `200` + cookie session |
| POST | `/api/v1/auth/forgot-password` | Public | `204`; `429 TOO_MANY_REQUESTS` khi vượt 30 request mỗi IP trong 15 phút |
| POST | `/api/v1/auth/reset-password` | Public | `204` |
| POST | `/api/v1/auth/activate` | Public | `200` + cookie session |
| POST | `/api/v1/auth/logout` | Authenticated | `204` |
| GET | `/api/v1/me` | Authenticated | Hồ sơ + `is_godmode` |
| PATCH | `/api/v1/me` | Authenticated | Đổi tên, locale |
| POST | `/api/v1/me/password` | Authenticated | `204`, hủy session khác và mọi link reset còn lại; password hiện tại sai đếm chung với login (`429 LOGIN_THROTTLED` khi vượt ngưỡng) |
| GET | `/api/v1/users` | Godmode | Danh sách user |
| PATCH | `/api/v1/users/{user_id}` | Godmode | Đúng một trong email, disabled, is_godmode |
| GET | `/api/v1/instance/settings` | Godmode | Timezone |
| PATCH | `/api/v1/instance/settings` | Godmode | Timezone (IANA) |
| GET | `/api/v1/instance/smtp` | Godmode | `null` nếu chưa cấu hình; không trả password, chỉ `has_password` |
| PUT | `/api/v1/instance/smtp` | Godmode | Vắng `password` giữ mật khẩu cũ; `null` xóa |
| POST | `/api/v1/instance/smtp/test` | Godmode | Gửi thử đồng bộ, `204` |
| GET | `/api/v1/instance/failed-emails` | Godmode | Email lỗi trong outbox; có `to_email`, `status` |
| POST | `/api/v1/instance/failed-emails/{id}/retry` | Godmode | `202`, gửi lại tay |
| GET | `/api/v1/instance/email-templates` | Godmode | Template `invite`/`password_reset` × `vi`/`en` |
| PUT | `/api/v1/instance/email-templates/{key}/{locale}` | Godmode | Sửa subject/body |
| POST | `/api/v1/instance/email-templates/{key}/{locale}/preview` | Godmode | Render với dữ liệu mẫu |
| GET | `/api/v1/workspaces` | Authenticated | Lọc theo membership; godmode thấy mọi workspace; `include_archived` |
| POST | `/api/v1/workspaces` | Godmode | `201`, seed 4 role |
| GET | `/api/v1/workspaces/{workspace_slug}` | workspace:read | Kèm `can` |
| PATCH | `/api/v1/workspaces/{workspace_slug}` | workspace:update | Chỉ đổi tên |
| POST | `/api/v1/workspaces/{workspace_slug}/archive` | Godmode | Archive |
| POST | `/api/v1/workspaces/{workspace_slug}/unarchive` | Godmode | Unarchive |
| GET | `/api/v1/workspaces/{workspace_slug}/projects` | WorkspaceMember | Lọc theo project:read; `include_archived` |
| POST | `/api/v1/workspaces/{workspace_slug}/projects` | project:create | `201` |
| GET | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}` | project:read | Kèm `can` |
| PATCH | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}` | project:update | Key bất biến |
| POST | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/archive` | project:delete | Archive |
| POST | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/unarchive` | project:delete | Unarchive |
| GET | `/api/v1/workspaces/{workspace_slug}/members` | member:read | Kèm role, role theo project (chỉ project người gọi đọc được), trạng thái, `invite` (nếu invited + member:create), `can` |
| POST | `/api/v1/workspaces/{workspace_slug}/members` | member:create | `201`, mời hoặc thêm ngay |
| PATCH | `/api/v1/workspaces/{workspace_slug}/members/{user_id}` | member:update | Bắt buộc gửi `role_id` (null được) để bỏ role |
| DELETE | `/api/v1/workspaces/{workspace_slug}/members/{user_id}` | member:delete | Thu hồi membership, `204` |
| POST | `/api/v1/workspaces/{workspace_slug}/members/{user_id}/resend-invite` | member:create | `202`, token mới; `429 RESEND_TOO_SOON` nếu lần gửi trước của lời mời chưa tới 60 giây (kiểm sau mọi cổng quyền, không ghi gì) |
| GET | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members` | member:read | Override hoặc role hiệu lực có project:read; `role_id`/`role_name` là role hiệu lực, kèm `is_override` |
| PUT | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members/{user_id}` | member:update | Role bắt buộc; người ngoài danh sách mà người gọi không có member:read ở workspace → `404` |
| DELETE | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members/{user_id}` | member:delete | Gỡ override, `204` |
| GET | `/api/v1/workspaces/{workspace_slug}/roles` | role:read | Kèm grant, số người giữ/override, cờ member admin và `can` |
| POST | `/api/v1/workspaces/{workspace_slug}/roles` | Godmode | `201` |
| PATCH | `/api/v1/workspaces/{workspace_slug}/roles/{role_id}` | Godmode | Đổi tên, mô tả |
| DELETE | `/api/v1/workspaces/{workspace_slug}/roles/{role_id}` | Godmode | `204`; đang gán → `ROLE_IN_USE` |
| PUT | `/api/v1/workspaces/{workspace_slug}/roles/{role_id}/grants` | Godmode | Thay cả bộ grant |
| POST | `/api/v1/workspaces/{workspace_slug}/roles/{role_id}/clone` | Godmode | `201` |
| GET | `/api/v1/workspaces/{workspace_slug}/assignable-roles?project=` | WorkspaceMember | Lọc theo 4.5 |
| GET | `/api/v1/permission-catalog` | Authenticated | Catalog cho ma trận grant |
| GET | `/api/v1/workspaces/{workspace_slug}/audit-logs` | WorkspaceMember | Lọc theo quyền xem audit (mục Khai báo quyền trên route); `names`, `request_count` |
| GET | `/api/v1/workspaces/{workspace_slug}/audit-logs.csv` | WorkspaceMember | Export CSV, cùng bộ lọc |
| GET | `/api/v1/audit-logs` | Godmode | Gồm cấp instance; `instance_only`, `workspace` |
| GET | `/api/v1/audit-logs.csv` | Godmode | Export CSV, gồm cấp instance |
| GET | `/api/v1/workspaces/{workspace_slug}/audit-actors` | WorkspaceMember | Người thực hiện trong phạm vi workspace |
| GET | `/api/v1/audit-actors` | Godmode | Người thực hiện mọi workspace; lọc `workspace` tùy chọn |
| GET | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/states` | state:read | Danh sách state theo vị trí; cursor không còn trỏ tới dòng trong project → `400 BAD_REQUEST` |
| POST | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/states` | state:create | `201`; state mới nằm cuối |
| PATCH | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/states/{state_id}` | state:update | Đổi tên |
| DELETE | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/states/{state_id}` | state:delete | `204`; bắt buộc `move_to` (state đích), chuyển mọi item kể cả bị ẩn và đã xóa mềm; `move_to` trùng state đang xóa, không tồn tại, hoặc thuộc project khác → `404 NOT_FOUND` |
| PUT | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/states/order` | state:update | Gửi cả danh sách, tối đa 200 state; mọi danh sách khác tập state hiện tại (thiếu, thừa, id của project hoặc workspace khác, id không tồn tại) → `409 CONFLICT` |
| GET | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/labels` | label:read | Danh sách label theo tên không phân biệt hoa thường; cursor không còn trỏ tới dòng trong project → `400 BAD_REQUEST` |
| POST | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/labels` | label:create | `201` |
| PATCH | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/labels/{label_id}` | label:update | Đổi tên, màu |
| DELETE | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/labels/{label_id}` | label:delete | `204`; gỡ label khỏi mọi item |
| GET | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items` | work_item:read | Lọc, phân trang; không có mô tả |
| POST | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items` | work_item:create | `201`, trả item một lần |
| GET | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/deleted` | work_item:delete | Item đã xóa mềm mà người gọi xóa được; đọc được cả khi project archive |
| GET | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}` | work_item:read | Kèm mô tả, con, link |
| PATCH | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}` | work_item:update | Chỉ field được gửi; xem nhóm field |
| DELETE | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}` | work_item:delete | `204`, xóa mềm cùng các con chưa xóa |
| POST | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}/restore` | work_item:delete | Khôi phục item và các con xóa cùng lần |
| POST | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}/links` | work_item:update | `201`; nhóm `structure` |
| DELETE | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}/links/{link_id}` | work_item:update | `204`; nhóm `structure` |
| GET | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}/comments` | comment:read | Cũ trước, mới sau |
| POST | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}/comments` | comment:create | `201` |
| PATCH | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}/comments/{comment_id}` | comment:update | Đánh dấu "đã sửa" |
| DELETE | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}/comments/{comment_id}` | comment:delete | `204`, xóa hẳn |
| GET | `/api/v1/workspaces/{workspace_slug}/projects/{project_key}/assignees` | project:read | Người có thể được giao: id và tên, không có email; cần `work_item:create` hoặc `work_item:update` nhóm `assignment` (service xét) |

Route chuẩn bị contract trả `501 NOT_IMPLEMENTED` cho tới khi service của lát tương ứng thay thân hàm.
Hiện còn stub `501`: `GET .../work-items/deleted`, `DELETE` và `POST .../restore` của work item, link, và comment
(M2). Các route còn lại, gồm state, label, work item, `assignees`, đã có service. Khi một lát xong, cập nhật mục này và cặp quyền tương ứng trong test ma trận.
