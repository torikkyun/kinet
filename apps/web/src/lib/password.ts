export const PASSWORD_MIN_LENGTH = 10
export const PASSWORD_MAX_LENGTH = 128

export type PasswordProblem = "too_short" | "too_long" | null

export function passwordProblem(password: string): PasswordProblem {
  if (password.length < PASSWORD_MIN_LENGTH) return "too_short"
  if (password.length > PASSWORD_MAX_LENGTH) return "too_long"
  return null
}
