# AGENTS.md — Frontend

Quy ước cho mọi thay đổi trong `apps/web`. Chạy lệnh từ thư mục gốc repo.
Kiến trúc: `ARCHITECTURE.md`. Giao diện: `DESIGN.md`. API: `docs/api-contract.md`.

## Lệnh

```bash
make docker-dev       # stack dev, web :3101
make web-lint         # oxlint
make web-typecheck    # tsc --noEmit
make web-build        # vite build
make web-test         # vitest
make contract         # sinh src/api/schema.gen.ts từ OpenAPI
cd apps/web && pnpm e2e   # Playwright trên stack prod, xem mục E2E
```

Thêm component shadcn: `pnpm exec shadcn add <tên>` trong `apps/web`.

## E2E

`apps/web/e2e/*.e2e.ts` chạy trên stack prod kèm Mailpit (`docker/compose.e2e.yml`). Dựng từ DB trống, đặt các biến `KINET_PROD_*` như job `deploy-smoke` trong `.github/workflows/ci.yml`, rồi chạy `pnpm e2e`:

```bash
docker compose -p kinet-e2e -f docker/compose.prod.yml -f docker/compose.e2e.yml up -d --build --wait
(cd apps/web && pnpm e2e)
docker compose -p kinet-e2e -f docker/compose.prod.yml -f docker/compose.e2e.yml down -v
```

Luồng ghi dữ liệu nên mỗi lần chạy cần DB trống: `down -v` trước khi `up`.

## Stack

React 19, TypeScript, TanStack Start + Router + Query, Vite, Tailwind 4, shadcn/ui, react-i18next, pnpm.
Vitest cho logic thuần, Playwright cho luồng chính.

## Quy ước bắt buộc

- Route chỉ khai báo `Route` và mount page, ≤ 12 dòng. Route sau đăng nhập nằm dưới `_app` (`ssr: false`).
- Workspace hiện tại trên URL: `/w/$workspaceSlug/...`.
- `features/<feature>/`: page, `hooks/` (TanStack Query, mutation), `components/`.
  Feature không import feature khác. Shared (`api`, `components`, `hooks`, `lib`) không import `features`.
- `api/client.ts` là transport duy nhất (`credentials: "include"`, ném `ApiError` có `code`).
  `api/endpoints/<feature>.ts` dựng path. Type lấy từ `api/schema.gen.ts`, không viết tay DTO.
- Không tự suy quyền. Ẩn/hiện nút theo `can` trong response (`useCan` chỉ đọc).
- Mọi chữ hiển thị qua i18n (`src/locales/vi.json`, `en.json`), kể cả lỗi dịch từ `code`.
- Mô tả và comment: Markdown, render có sanitize.
- File kebab-case, export có tên, alias `@/`. Không thêm dependency hay state toàn cục khi chưa cần.

## Skill

Đọc `.agents/skills/<tên>/SKILL.md` rồi làm theo:

- Khi code: `ponytail`; giao diện: `deslop-ui`, `shadcn`, và `ui-sdk` khi shadcn không có component cần dùng hoặc có nhưng không đáp ứng (xem `DESIGN.md`).
- Trước khi commit: `tidy`, chỉ trên file vừa sửa.
- Khi review: `code-review`; thay đổi giao diện thì thêm `deslop-ui`, soi trên màn hình thật; thay đổi chạm auth, quyền, token hoặc input từ ngoài thì thêm `security-audit` (chế độ hướng dẫn).

## Không đụng

- `src/routeTree.gen.ts`, `src/api/schema.gen.ts` (file sinh).
- `src/components/ui/*` (shadcn CLI quản lý).
- `pnpm-lock.yaml` ngoài lệnh pnpm, `node_modules`, `.env`, build output.
- `apps/api`. Đổi API phải qua commit contract riêng (`docs/api-contract.md`).
- Không commit, push hay tạo PR khi chưa được giao.

## Definition of Done

1. `make web-lint`, `make web-typecheck`, `make web-build`, `make web-test` xanh.
2. Chữ mới có cả `vi` và `en`.
3. Luồng chính bị đổi có test Playwright.
4. Không lỗi console; đã kiểm bằng mắt theo mục "Kiểm bằng mắt" của `DESIGN.md`.
5. Commit nhỏ, Conventional Commits (`feat(web/planning): ...`), ghi ID yêu cầu.
