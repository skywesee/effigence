import { useEffect, useState } from "react"
import { cn } from "@/lib/utils"

/** "updated Ns ago", ticking every second so the page is visibly alive. */
export function Ago({ iso, className }: { iso?: string; className?: string }) {
  const [, force] = useState(0)
  useEffect(() => { const id = setInterval(() => force(n => n + 1), 1000); return () => clearInterval(id) }, [])
  if (!iso) return null
  const t = Date.parse(iso.replace(" ", "T"))
  const secs = Math.max(0, Math.round((Date.now() - t) / 1000))
  const stale = secs > 15
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-xs tabular-nums", stale ? "text-amber-500" : "text-muted-foreground", className)}>
      <span className={cn("size-1.5 rounded-full", stale ? "bg-amber-500" : "animate-pulse bg-emerald-500")} />
      {secs < 1 ? "just now" : `${secs}s ago`}
    </span>
  )
}
