import {
  useInfiniteQuery,
  useMutation,
  useQueryClient,
  type InfiniteData,
} from "@tanstack/react-query"

import {
  listEmailTemplates,
  previewEmailTemplate,
  updateEmailTemplate,
  type EmailTemplateKey,
  type EmailTemplateList,
  type EmailTemplateLocale,
  type EmailTemplatePreviewRequest,
  type EmailTemplateUpdate,
} from "@/api/endpoints/instance"
import { queryKeys } from "@/api/query-keys"

export function useEmailTemplates() {
  return useInfiniteQuery({
    queryKey: queryKeys.instanceEmailTemplates,
    queryFn: ({ pageParam }) => listEmailTemplates(pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
  })
}

export function useUpdateEmailTemplate() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({
      key,
      locale,
      input,
    }: {
      key: EmailTemplateKey
      locale: EmailTemplateLocale
      input: EmailTemplateUpdate
    }) => updateEmailTemplate(key, locale, input),
    onSuccess: (updated) => {
      queryClient.setQueryData<InfiniteData<EmailTemplateList, string | null>>(
        queryKeys.instanceEmailTemplates,
        (current) => {
          if (!current) return current
          return {
            ...current,
            pages: current.pages.map((page) => ({
              ...page,
              items: page.items.map((item) =>
                item.key === updated.key && item.locale === updated.locale
                  ? updated
                  : item,
              ),
            })),
          }
        },
      )
    },
  })
}

export function usePreviewEmailTemplate() {
  return useMutation({
    mutationFn: ({
      key,
      locale,
      input,
    }: {
      key: EmailTemplateKey
      locale: EmailTemplateLocale
      input: EmailTemplatePreviewRequest
    }) => previewEmailTemplate(key, locale, input),
  })
}
