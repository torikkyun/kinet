export function initials(name: string): string {
  const words = name
    .replace(/\s+\([^)]*\)$/, "")
    .split(/[\s@]+/)
    .filter((word) => /^\p{L}/u.test(word))
  const first = words[0]?.[0] ?? ""
  const last = name.includes("@") || words.length < 2 ? "" : (words.at(-1)?.[0] ?? "")
  return (first + last).toUpperCase()
}
