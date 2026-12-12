import { useMutation, useQueryClient } from "@tanstack/react-query"

import { activate, forgotPassword, login, resetPassword } from "@/api/endpoints/auth"
import { createSetup, type SetupCreate } from "@/api/endpoints/setup"
import { queryKeys } from "@/api/query-keys"

export function useLogin() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ email, password }: { email: string; password: string }) =>
      login(email, password),
    onSuccess: (me) => {
      // C1: xóa cache của phiên trước trước khi ghi người đăng nhập mới.
      queryClient.clear()
      queryClient.setQueryData(queryKeys.me, me)
    },
  })
}

export function useCreateSetup() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (input: SetupCreate) => createSetup(input),
    onSuccess: (me) => {
      queryClient.setQueryData(queryKeys.me, me)
    },
  })
}

export function useForgotPassword() {
  return useMutation({ mutationFn: (email: string) => forgotPassword(email) })
}

export function useResetPassword() {
  return useMutation({
    mutationFn: ({ token, password }: { token: string; password: string }) =>
      resetPassword(token, password),
  })
}

export function useActivate() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ token, name, password }: { token: string; name: string; password: string }) =>
      activate(token, name, password),
    onSuccess: (me) => {
      // C1: kích hoạt cũng đăng nhập luôn, không được giữ cache của phiên trước.
      queryClient.clear()
      queryClient.setQueryData(queryKeys.me, me)
    },
  })
}
