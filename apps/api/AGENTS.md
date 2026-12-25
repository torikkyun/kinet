# AGENTS.md — Backend

Quy ước cho mọi thay đổi trong `apps/api`. Chạy lệnh từ thư mục gốc repo.
Kiến trúc: `ARCHITECTURE.md`. Quy ước API và mã lỗi: `docs/api-contract.md`.

## Lệnh

```bash
make docker-dev            # Postgres + API :8000 + worker + web :3101 + Mailpit :8025
make docker-down           # tắt stack, giữ volume
make psql                  # psql vào DB dev
make test                  # pytest trên postgres-test
make lint                  # ruff check + format --check
make fmt                   # ruff format
make contract              # sinh docs/openapi.json + apps/web/src/api/schema.gen.ts
make migration-new message="..."
make migration-up
make seed                  # dữ liệu nền (catalog, template mặc định); idempotent
make seed-demo             # dữ liệu mẫu để xem UI dev; chỉ dùng với PUBLIC_URL HTTP và COOKIE_SECURE=false
```

## Stack

Python 3.14, FastAPI, SQLModel/SQLAlchemy sync, Alembic, PostgreSQL 18, psycopg, uv, ruff, pytest.

## Quy ước bắt buộc

- Layout `src/modules/<feature>/{models,schemas,router,service,rules}.py`. `rules.py` là luật thuần, không chạm DB.
  `work_items` thêm `relations.py` (cha con, link) và `comments.py`.
- `modules → core`. `core` không import `modules`. Module khác chỉ gọi hàm public trong `service.py`.
  `access`, `audit`, `outbox` không import module nghiệp vụ. `access` chỉ được đọc `models.py` của
  `identity` và `workspaces`, không import `service.py` của chúng. `identity` được phép import
  `workspaces.models` và chỉ được ghi bảng `invitation`. `instance` được đọc `identity.models`
  để tra địa chỉ trong email lỗi, không import `identity.service`. `audit` chỉ được đọc
  `models.py` của `identity`, `workspaces`, `access` và dùng `access.filters`; không import
  `service.py` của các module đó.
  `work_items` chỉ đọc `models.py` của `identity`, `workspaces`, không import `service.py` của chúng;
  `audit` được đọc thêm `work_items/models.py`. Chiều `workspaces → work_items` được phép: `workspaces.service`
  gọi `work_items.service.seed_project_states()` khi tạo project.
- Router mỏng: khai báo quyền → gọi service → `response_model`. Không query trong router.
- **Mọi route khai báo đúng một trong `Public`, `Authenticated`, `WorkspaceMember`,
  `Can(resource, action)`, `Godmode`.** Test meta fail nếu thiếu hoặc khai báo hai loại.
- **Không file nào trong `modules/` gọi `commit()`.** Mỗi request một transaction, commit ở cuối request trong `get_session`.
  Route luôn dùng `SessionDep` (`Depends(get_session, scope="function")`) để commit xong trước khi gửi response.
- **Mọi mutation gọi `audit.record()`** cho từng entity bị đổi, cùng transaction.
- Email và việc nền: `outbox.enqueue()` cùng transaction, worker gửi. Không gọi SMTP trong request (trừ gửi thử SMTP của godmode).
  Worker chạy at-least-once: handler phải idempotent.
- Lỗi: `raise AppError(ErrorCode.X, status, params)`. Không dùng `HTTPException`, không trả câu chữ.
- Không kiểm tra quyền theo tên role hay loại user. Mọi quyết định đi qua `access.policy`.
- ID: `uuid.uuid7()`. Thời gian: UTC; "hôm nay" và tuần dùng `core/time.py`.
- Không trả ra API, log hay audit: mật khẩu, mật khẩu SMTP, token. Token đi trong body POST, không đặt trên URL.
- Không xóa cứng `app_user`, `work_item` (dùng `deleted_at`).
- Model mới import ở `src/infra/db/base.py`; router mới đăng ký ở `src/main.py`.
- Config qua `src/core/config.py` + env. Không hardcode secret, host.

## Contract-first

1. Contract commit: `schemas.py` + route khai báo quyền và `response_model`, thân hàm trả 501.
   Chạy `make contract`, cập nhật `docs/api-contract.md` nếu thêm mã lỗi hoặc luật.
2. Slice service thay thân hàm. Đổi contract sau khi merge là commit contract riêng.

`can` là model có tên trong `access/schemas.py`, đủ khóa theo mục `can` của `docs/api-contract.md`; route trả kèm `can` phải
khai báo đúng model đó trong `response_model`. Ngoại lệ: `WorkItemCan` và `CommentCan` nằm ở `work_items/schemas.py`.

## Migration

- Một revision mỗi thay đổi schema, commit riêng. Không sửa revision đã merge.
- Sửa model → `make migration-new` → đọc lại file sinh ra → `make migration-up`.

## Test

- `tests/unit` (luật thuần), `tests/integration` (HTTP + Postgres thật), `tests/permission_matrix`, `tests/leak`,
  `tests/meta` (mọi route khai báo quyền, `response_model`, dùng `SessionDep`).
- Schema test tạo bằng Alembic. DB test phải có hậu tố `_test`.

## Skill

Đọc `.agents/skills/<tên>/SKILL.md` rồi làm theo:

- Khi code: `ponytail`.
- Trước khi commit: `tidy`, chỉ trên file vừa sửa.
- Khi review: `code-review`; thay đổi chạm auth, quyền, token hoặc input từ ngoài thì thêm `security-audit` (chế độ hướng dẫn).

## Không đụng

- Migration đã merge, `uv.lock` (do uv sinh), `.env` thật, cache, build output.
- Code ngoài phạm vi task. Không commit, push hay tạo PR khi chưa được giao.

## Definition of Done

1. `make lint`, `make test` xanh; logic mới có test happy path + lỗi chính.
2. Route mới có đúng một khai báo quyền; mutation mới có audit và test kiểm bản ghi audit.
3. Đổi model → migration mới, `make migration-up` và `make seed` sạch.
4. Đổi API → `make contract` đã chạy, `docs/api-contract.md` cập nhật.
5. Commit nhỏ, Conventional Commits (`feat(access): ...`), ghi ID yêu cầu (A-xx, W-xx, P-xx).
6. Không secret, không file sinh ngoài ý muốn.
