import type { Project, ProjectUpdate } from "@/api/endpoints/projects"

export type ProjectFormValues = {
  name: string
  description: string
  start_date: string
  target_date: string
}

export function suggestProjectKey(name: string): string {
  const normalized = name
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .replace(/[đĐ]/g, "D")
    .toUpperCase()
    .replace(/[^A-Z0-9]/g, "")
  if (!normalized) return ""

  const key = /^[A-Z]/.test(normalized) ? normalized : `P${normalized}`
  return key.length === 1 ? `${key}1` : key.slice(0, 10)
}

export function projectFormValues(project: Project): ProjectFormValues {
  return {
    name: project.name,
    description: project.description ?? "",
    start_date: project.start_date ?? "",
    target_date: project.target_date ?? "",
  }
}

export function projectUpdateFromForm(
  project: Pick<Project, "name" | "description" | "start_date" | "target_date">,
  values: ProjectFormValues,
): ProjectUpdate {
  const update: ProjectUpdate = {}
  const name = values.name.trim()
  const description = values.description.trim() || null
  const startDate = values.start_date || null
  const targetDate = values.target_date || null

  if (name !== project.name) update.name = name
  if (description !== (project.description ?? null)) update.description = description
  if (startDate !== (project.start_date ?? null)) update.start_date = startDate
  if (targetDate !== (project.target_date ?? null)) update.target_date = targetDate

  return update
}
