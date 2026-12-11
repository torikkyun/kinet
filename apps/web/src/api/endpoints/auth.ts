import { api } from "@/api/client"

// TODO(M1): chốt shape response (user + session) khi API đăng nhập thật có.
export function login(email: string, password: string) {
  return api<unknown>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  })
}
