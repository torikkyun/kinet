import { useEffect, useRef, useState, type FormEvent } from "react"
import { Link, useNavigate, useSearch } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import { ApiError } from "@/api/client"
import { Button } from "@/components/ui/button"
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { PasswordInput } from "@/components/password-input"
import { useSetupStatus } from "@/hooks/use-setup-status"
import { useMe } from "@/hooks/use-me"
import { goTo } from "@/lib/navigation"
import { internalPath, isAuthPath } from "@/lib/redirect"
import { AuthCard } from "@/features/auth/components/auth-card"
import { ErrorAlert } from "@/components/error-alert"
import { useLogin } from "@/features/auth/hooks/use-auth-actions"

export function LoginPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const search = useSearch({ from: "/login" })
  const setupStatus = useSetupStatus()
  const me = useMe()
  const loginMutation = useLogin()
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const passwordRef = useRef<HTMLInputElement>(null)

  const redirect = internalPath(search.redirect)
  const redirectPath = redirect?.split(/[?#]/)[0]
  const target = redirect && redirectPath && !isAuthPath(redirectPath) ? redirect : "/"

  useEffect(() => {
    if (setupStatus.data && !setupStatus.data.closed) {
      void navigate({ to: "/setup", replace: true })
    }
  }, [setupStatus.data, navigate])

  useEffect(() => {
    // D2: đã đăng nhập thì rời form, bỏ redirect trỏ về trang auth để không lặp.
    // Cache còn dữ liệu cũ nhưng lần tải lại vừa 401 thì không coi là đã đăng nhập.
    if (me.data && !me.isError) goTo(navigate, target)
  }, [me.data, me.isError, target, navigate])

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    try {
      await loginMutation.mutateAsync({ email, password })
    } catch (error) {
      // R9: lỗi thuộc ô nào thì focus ô đó, lỗi khác đưa focus về nút gửi.
      if (error instanceof ApiError && error.code === "INVALID_CREDENTIALS") {
        passwordRef.current?.focus()
      } else {
        // Nút còn disabled tới lần render kế tiếp nên chờ một frame mới focus được.
        requestAnimationFrame(() =>
          form.querySelector<HTMLButtonElement>('button[type="submit"]')?.focus()
        )
      }
    }
  }

  const code = loginMutation.error instanceof ApiError ? loginMutation.error.code : null
  const invalidCredentials = code === "INVALID_CREDENTIALS"
  const hint = invalidCredentials ? t("login.invalidHint") : undefined

  return (
    <AuthCard
      title={t("login.title")}
      description={t("login.description")}
      footer={
        <Button variant="link" size="sm" nativeButton={false} render={<Link to="/forgot" />}>
          {t("login.forgot")}
        </Button>
      }
    >
      <form onSubmit={handleSubmit}>
        <FieldGroup>
          <Field data-invalid={invalidCredentials || undefined}>
            <FieldLabel htmlFor="email">{t("login.email")}</FieldLabel>
            <Input
              id="email"
              type="email"
              autoComplete="username"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              aria-invalid={invalidCredentials || undefined}
              required
            />
          </Field>
          <Field data-invalid={invalidCredentials || undefined}>
            <FieldLabel htmlFor="password">{t("login.password")}</FieldLabel>
            <PasswordInput
              id="password"
              ref={passwordRef}
              autoComplete="current-password"
              value={password}
              onValueChange={setPassword}
              aria-invalid={invalidCredentials || undefined}
              required
            />
          </Field>
          {loginMutation.isError && <ErrorAlert error={loginMutation.error} hint={hint} />}
          <Button type="submit" disabled={loginMutation.isPending}>
            {loginMutation.isPending ? t("login.submitting") : t("login.submit")}
          </Button>
        </FieldGroup>
      </form>
    </AuthCard>
  )
}
