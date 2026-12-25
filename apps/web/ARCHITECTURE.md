# ARCHITECTURE.md — Frontend

TanStack Start (Nitro node server) phục vụ app. Phần sau đăng nhập tắt SSR, dữ liệu tải ở client
qua TanStack Query, gọi REST JSON tới FastAPI.

## Luồng

```
route → feature page → feature hook (TanStack Query) → api/endpoints → api/client → /api/v1
```

- Page render UI, giữ state thuần UI (dialog, tab, draft).
- Hook giữ server state: query key, mutation, invalidate, cập nhật lạc quan (kéo thả board, Gantt).
- Endpoint dựng path, không JSX. Client gắn cookie, parse lỗi `{error: {code, params}}` thành `ApiError`.

## Layout

```
apps/web/src/
  api/          client.ts, schema.gen.ts (sinh), endpoints/<feature>.ts, query-keys.ts
  locales/      vi.json, en.json
  components/   ui/ (shadcn), layout/ (sidebar, workspace switcher, user menu), page-header.tsx
  hooks/        dùng chung: use-me, use-can, use-workspaces, use-projects…
  lib/          tiện ích thuần
  features/     home, auth, account, godmode, workspaces, members, roles, audit,
                work-items (M2), planning (M3)
  routes/       __root.tsx, login.tsx, _app/ (ssr: false), _app/w/$workspaceSlug/...
e2e/            Playwright
```

## Ranh giới

```
routes → features → api / hooks / components / lib
shared → không import features
```

## Dữ liệu và xác thực

- Cookie session httpOnly do API đặt. FE không giữ token.
- `use-me` tải user hiện tại; `401` → chuyển về `/login`.
- Dev: web :3101 gọi API :8000 (`VITE_API_URL`). Prod: cùng origin qua Caddy, `/api` → API.
- Ngôn ngữ lấy từ `User.locale`, đổi được trong menu user.
