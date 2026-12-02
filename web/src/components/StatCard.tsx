import { Card, CardContent } from "@/components/ui/card"
import CountUp from "@/components/CountUp"
import type { LucideIcon } from "lucide-react"
import { cn } from "@/lib/utils"

export function StatCard({
  label, value, unit, prefix, icon: Icon, decimals = 2, hint, accent = "text-primary", live,
}: {
  label: string; value: number; unit?: string; prefix?: string; icon: LucideIcon
  decimals?: number; hint?: string; accent?: string; live?: boolean
}) {
  return (
    <Card className="group relative overflow-hidden transition-all hover:-translate-y-0.5 hover:shadow-md">
      <span className="pointer-events-none absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-foreground/[0.07] to-transparent transition-transform duration-700 group-hover:translate-x-full" />
      <CardContent className="space-y-2">
        <div className="flex items-center gap-2">
          <span className={cn("grid size-7 place-items-center rounded-md bg-muted", accent)}>
            <Icon className="size-3.5" />
          </span>
          <span className="text-xs font-medium text-muted-foreground">{label}</span>
          {live && (
            <span className="ml-auto flex items-center gap-1 text-[10px] font-medium uppercase tracking-wide text-emerald-500">
              <span className="size-1.5 animate-pulse rounded-full bg-emerald-500" />live
            </span>
          )}
        </div>
        <div className="flex items-baseline gap-1">
          {prefix && <span className="text-xl font-semibold">{prefix}</span>}
          <CountUp to={value} duration={0.8} decimals={decimals}
            className="font-mono text-2xl font-semibold tabular-nums" />
          {unit && <span className="text-xs text-muted-foreground">{unit}</span>}
        </div>
        {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
      </CardContent>
    </Card>
  )
}
