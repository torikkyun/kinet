import { useMutation } from "@tanstack/react-query"

import { changePassword, type PasswordChange } from "@/api/endpoints/auth"

export function useChangePassword() {
  return useMutation({
    mutationFn: (input: PasswordChange) => changePassword(input),
  })
}
