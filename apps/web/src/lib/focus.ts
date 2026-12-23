// Nút submit còn disabled tới lần render kế tiếp nên chờ một frame mới focus được.
export function focusSubmitAfterRender(form: HTMLFormElement) {
  requestAnimationFrame(() =>
    form.querySelector<HTMLButtonElement>('button[type="submit"]')?.focus()
  )
}
