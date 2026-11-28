import { Badge } from "@/components/ui/badge"

export function StatusBadge({ status }: { status: string }) {
  const variant =
    status === "completed" || status === "resolved"
      ? "default"
      : status === "failed" || status === "escalated"
        ? "destructive"
        : "secondary"

  return <Badge variant={variant}>{status}</Badge>
}
// Render ticket status badge component
