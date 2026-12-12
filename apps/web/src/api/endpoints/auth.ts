import { api } from "@/api/client"
import type { components } from "@/api/schema.gen"

export type Me = components["schemas"]["MeRead"]
export type ProfileUpdate = components["schemas"]["ProfileUpdate"]
export type PasswordChange = components["schemas"]["PasswordChange"]

export function login(email: string, password: string) {
  return api<Me>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  })
}

export function logout() {
  return api<void>("/auth/logout", { method: "POST" })
}

export function getMe() {
  return api<Me>("/me")
}

export function updateProfile(input: ProfileUpdate) {
  return api<Me>("/me", { method: "PATCH", body: JSON.stringify(input) })
}

export function changePassword(input: PasswordChange) {
  return api<void>("/me/password", { method: "POST", body: JSON.stringify(input) })
}

export function forgotPassword(email: string) {
  return api<void>("/auth/forgot-password", {
    method: "POST",
    body: JSON.stringify({ email }),
  })
}

export function resetPassword(token: string, password: string) {
  return api<void>("/auth/reset-password", {
    method: "POST",
    body: JSON.stringify({ token, password }),
  })
}

export function activate(token: string, name: string, password: string) {
  return api<Me>("/auth/activate", {
    method: "POST",
    body: JSON.stringify({ token, name, password }),
  })
}
