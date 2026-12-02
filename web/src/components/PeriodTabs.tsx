import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import type { Period } from "@/lib/api"

const OPTS: { v: Period; l: string }[] = [
  { v: "today", l: "Today" }, { v: "24h", l: "24h" },
  { v: "week", l: "Week" }, { v: "month", l: "Month" }, { v: "all", l: "All" },
]

export function PeriodTabs({ value, onChange }: { value: Period; onChange: (p: Period) => void }) {
  return (
    <Tabs value={value} onValueChange={v => onChange(v as Period)}>
      <TabsList>
        {OPTS.map(o => <TabsTrigger key={o.v} value={o.v} className="text-xs">{o.l}</TabsTrigger>)}
      </TabsList>
    </Tabs>
  )
}
