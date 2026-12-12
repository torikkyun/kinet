export function initials(name: string): string {
  const words = name.split(/[\s@]+/).filter(Boolean)
  const first = words[0]?.[0] ?? ""
  const last = name.includes("@") ? "" : (words.at(-1)?.[0] ?? "")
  return (first + last).toUpperCase()
}
