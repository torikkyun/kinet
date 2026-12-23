import { useQuery } from "@tanstack/react-query"

import { listWorkspaces } from "@/api/endpoints/workspaces"
import { queryKeys } from "@/api/query-keys"

export function useWorkspaces() {
  return useQuery({
    queryKey: queryKeys.workspaces,
    queryFn: () => listWorkspaces(true),
  })
}
