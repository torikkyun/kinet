# ARCHITECTURE.md — Backend

Một process API (FastAPI), một process worker (cùng image), một PostgreSQL 18. Không scale ngang.

## Luồng request

```
middleware (request_id, actor, locale) → router (Can/Public) → service → session → Postgres
                                                                 └─ audit.record / outbox.enqueue (cùng transaction)
get_session: commit cuối request, lỗi thì rollback
```

## Layout

```
apps/api/
  src/main.py          tạo app, middleware, exception handler, đăng ký router
  src/worker.py        poll bảng outbox mỗi 5 giây, gửi email, thử lại
  src/core/            config, db, security, origin, context, errors, pagination,
                       schemas, time, logging
  src/modules/         identity, workspaces, access, audit, instance, outbox, health,
                       work_items (M2), planning (M3)
  src/infra/db/        base.py gom model cho Alembic, seed.py
  alembic/versions/
  tests/{unit,integration,permission_matrix,leak,meta}/
```

## Nền móng dùng chung

| Thành phần | Nơi | Trách nhiệm |
| --- | --- | --- |
| RequestContext | `core/context.py` | request_id, actor, ip, user_agent, locale qua `contextvars`; header `X-Request-Id` do server sinh, giá trị client gửi bị bỏ qua; user_agent cắt 512 ký tự |
| Unit of work | `core/db.py` `get_session` | Một transaction mỗi request, commit ở cuối |
| Lỗi chuẩn | `core/errors.py` | `AppError(code, status, params)`, enum `ErrorCode`, handler đổi 422 sang dạng chuẩn |
| Thời gian | `core/time.py` | "Hôm nay", tuần bắt đầu thứ Hai theo timezone instance |
| Log | `core/logging.py` | JSON kèm request_id; lọc field nhạy cảm |
| `audit.record()` | `modules/audit` | Diff before/after, bỏ field nhạy cảm, `session.add`, không commit |
| `outbox.enqueue()` | `modules/outbox` | Ghi việc nền cùng transaction |
| `policy` | `modules/access/policy.py` | Kiểm tra quyền và chống leo thang hàm thuần |
| `permission_filter` | `modules/access/filters.py` | Grant + scope → điều kiện `where` cho list và số liệu |
| `Can` / `Public` / `Authenticated` / `WorkspaceMember` / `Godmode` | `modules/access/deps.py` | Dependency bắt buộc trên mọi route, mỗi route đúng một loại |

Chiều import của `access`: chỉ đọc `models.py` của `identity` và `workspaces`, không import
`service.py` của chúng. `identity`, `workspaces` và `instance` dùng `access` (gồm `policy.py`) bình
thường; mọi đường đổi membership phải đi qua hàm chống leo thang trong `access.policy`.
`instance` được đọc `identity.models` để lấy địa chỉ email của job lỗi, không import
`identity.service`; `identity` được phép import `workspaces.models` và chỉ được ghi bảng
`invitation`.
`identity.email` gọi public `instance.service.send_email()`.

Worker dọn `login_throttle` hết cửa sổ và `user_session` hết hạn mỗi giờ một lần, không phải mỗi
chu kỳ poll 5 giây.
`audit` chỉ đọc `models.py` của `identity`, `workspaces`, `access`, `work_items` và dùng `access.filters` để lọc
quyền xem; không import `service.py` của các module đó.
`work_items` chỉ đọc `models.py` của `identity`, `workspaces`; `workspaces.service` gọi
`work_items.service.seed_project_states()` khi tạo project.

## DB

- UUIDv7 cho mọi khóa. Ngày không giờ là `date`, thời điểm là `timestamptz`.
- Hai user Postgres: `kinet_owner` chạy migration, `kinet_app` cho API và worker. Chỉ bước migrate có URL của owner.
- `kinet_app` không có `UPDATE`/`DELETE`/`TRUNCATE` trên `audit_log` (trigger chặn cả với owner), không có `DELETE` trên `app_user`, `work_item`.
- Mật khẩu hash scrypt có salt. Mật khẩu SMTP mã hóa Fernet, khóa từ `SECRET_KEY`.

## Proxy và IP

IP client lấy từ `request.client.host`. Uvicorn chỉ đọc header proxy từ địa chỉ trong `FORWARDED_ALLOW_IPS`
(prod: Caddy). Code không tự parse `X-Forwarded-For`.

## Auth

Session lưu bảng DB, cookie httpOnly `kinet_session`. Đăng xuất, disable user, thu hồi membership
có hiệu lực ở request kế tiếp vì mỗi request đọc session và trạng thái user từ DB.

## Môi trường

- Dev `docker/compose.dev.yml`: `postgres-dev`, `dbx`, `api-dev`, `worker-dev`, `web-dev`, `mailpit`.
- Test `docker/compose.test.yml`: `postgres-test`, `api-test`, `mailpit-test`.
- Prod `docker/compose.prod.yml`: `postgres`, `migrate`, `api`, `worker`, `web`, `caddy`, `backup`.
  `migrate` chạy một lần: `alembic upgrade head` rồi `seed`. `api` và `worker` chờ nó xong.
