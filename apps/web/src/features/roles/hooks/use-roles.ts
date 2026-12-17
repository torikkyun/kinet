import { useQuery } from "@tanstack/react-query";

import { listPermissionCatalog, listRoles } from "@/api/endpoints/roles";
import { queryKeys } from "@/api/query-keys";

export function useRoles(workspaceSlug: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.workspaceRoles(workspaceSlug),
    queryFn: () => listRoles(workspaceSlug),
    enabled,
  });
}

export function usePermissionCatalog(enabled = true) {
  return useQuery({
    queryKey: queryKeys.permissionCatalog,
    queryFn: listPermissionCatalog,
    enabled,
  });
}
