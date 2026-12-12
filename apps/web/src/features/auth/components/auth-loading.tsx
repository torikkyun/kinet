import { Skeleton } from "@/components/ui/skeleton"

export function AuthLoading() {
  return (
    <div className="flex min-h-svh items-center justify-center p-6">
      <Skeleton className="h-72 w-full max-w-sm" />
    </div>
  )
}
