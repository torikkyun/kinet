import { useQuery } from "@tanstack/react-query"

import { getSetupStatus } from "@/api/endpoints/setup"
import { queryKeys } from "@/api/query-keys"

export function useSetupStatus() {
  return useQuery({
    queryKey: queryKeys.setup,
    queryFn: getSetupStatus,
    retry: false,
  })
}
