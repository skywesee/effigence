import { useState } from "react"
import { Area, AreaChart, CartesianGrid, Line, XAxis, YAxis } from "recharts"
import { Brain, IndianRupee, Leaf, CalendarDays, Lightbulb, Power, Clock } from "lucide-react"
import { Card, CardContent } from "@/components/ui/card"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { PageHeader, Section, Group, Figure } from "@/components/layout/Page"
import { Chip } from "@/components/Chip"
import { Badge } from "@/components/ui/badge"
import { Progress } from "@/components/ui/progress"
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart"
import { Skeleton } from "@/components/ui/skeleton"
import { PeriodTabs } from "@/components/PeriodTabs"
import { Reveal } from "@/components/Reveal"
import CountUp from "@/components/CountUp"
import { Empty } from "./Overview"
import { usePoll } from "@/hooks/usePoll"
import { useLive } from "@/hooks/useLive"
import { api, type Period } from "@/lib/api"
import { clock, rs } from "@/lib/format"

const cfg = {
  kwh: { label: "Predicted kWh/day", color: "var(--chart-1)" },
  hi: { label: "High", color: "var(--chart-4)" },
} satisfies ChartConfig

interface Input { key: string; label: string; value: number; unit: string; note: string }

export default function Prediction() {
  const [period, setPeriod] = useState<Period>("today")
  const { tick, connected } = useLive()
  const { data: detail } = usePoll(
    () => fetch("/api/prediction").then(r => r.json()) as Promise<{ inputs: Input[]; tariff: number }>,
    [], 5000)
  const { data: hist } = usePoll(() => api.predictions(period), [period], 15000)

  const p = tick?.prediction
  if (!p) return <div className="space-y-4"><Skeleton className="h-9 w-56" /><Skeleton className="h-64" /></div>

  const pts = hist?.points ?? []
  const maxIn = Math.max(...(detail?.inputs ?? []).map(i => Math.abs(i.value)), 1)

  return (
    <div className="space-y-5">
      <PageHeader title="Prediction"
        description={`What the ${p.model} model forecasts for the whole home.`}>
        <Chip tone={connected ? "green" : "neutral"}>{connected ? "live" : "polling"}</Chip>
        <Chip tone="violet">{p.model}</Chip>
      </PageHeader>

      <Reveal>
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Big icon={Brain} label="Forecast today" value={p.daily_kwh} unit="kWh" decimals={2} accent="text-primary" />
          <Big icon={IndianRupee} label="That costs" value={p.daily_cost} prefix="₹" decimals={2} accent="text-blue-500" />
          <Big icon={Leaf} label="Carbon" value={p.daily_co2} unit="kg CO₂" decimals={2} accent="text-emerald-500" />
          <Big icon={CalendarDays} label="At this rate, a month" value={p.monthly_cost} prefix="₹" decimals={0} accent="text-violet-500" />
        </div>
      </Reveal>

      <Tabs defaultValue="forecast">
        <TabsList>
          <TabsTrigger value="forecast">Forecast</TabsTrigger>
          <TabsTrigger value="decision">Decision</TabsTrigger>
          <TabsTrigger value="inputs">Model inputs</TabsTrigger>
        </TabsList>

        <TabsContent value="forecast" className="mt-4 space-y-4">
      <div className="grid gap-4">
        <Section title="Forecast over time"
          description="Every prediction the model has made, averaged per interval. The band shows its range."
          actions={<PeriodTabs value={period} onChange={setPeriod} />}>
          <div>
            {pts.length < 2 ? <Empty note="Not enough predictions logged yet." /> : (
              <ChartContainer config={cfg} className="h-[260px] w-full">
                <AreaChart data={pts} margin={{ left: 4, right: 8, top: 8 }}>
                  <defs>
                    <linearGradient id="gpred" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--color-kwh)" stopOpacity={0.3} />
                      <stop offset="100%" stopColor="var(--color-kwh)" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid vertical={false} strokeDasharray="3 3" />
                  <XAxis dataKey="t" tickLine={false} axisLine={false} tickMargin={8} minTickGap={28}
                    tickFormatter={(v: string) => (v.length > 10 ? clock(v) : v.slice(5))} />
                  <YAxis tickLine={false} axisLine={false} width={44}
                    tickFormatter={(v: number) => `${v}`} />
                  <ChartTooltip content={<ChartTooltipContent indicator="line" />} />
                  <Area dataKey="hi" type="monotone" stroke="none" fill="var(--color-hi)" fillOpacity={0.08} />
                  <Area dataKey="kwh" type="monotone" stroke="var(--color-kwh)" strokeWidth={2} fill="url(#gpred)" />
                  <Line dataKey="lo" type="monotone" stroke="var(--color-hi)" strokeWidth={1} dot={false} strokeDasharray="3 3" />
                </AreaChart>
              </ChartContainer>
            )}
          </div>
        </Section>
      </div>
        </TabsContent>

        <TabsContent value="decision" className="mt-4 space-y-4">
        <Section title="What it decided" description="The Q-learning controller's current call."
          actions={<Chip tone={p.occupied ? "green" : "neutral"}>{p.occupied ? "occupied" : "empty"}</Chip>}>
          <div className="space-y-4">
            <div className="rounded-lg border bg-muted/40 p-3">
              <p className="text-sm font-medium">{p.decision || "—"}</p>
              <p className="mt-1 text-xs text-muted-foreground">
                {p.occupied
                  ? "Someone is in the room, so loads stay on."
                  : "The room reads empty, so non-essential loads get trimmed."}
              </p>
            </div>
            <State icon={Power} label="Socket relay" value={p.relay} on={p.relay === "ON"} />
            <State icon={Lightbulb} label="Smart light" value={p.light_on ? "ON" : "OFF"} on={p.light_on} />
            <div className="flex items-center gap-3 border-t pt-3 text-xs text-muted-foreground">
              <Clock className="size-3.5" />
              <span>Updated {clock(p.updated)}</span>
              <span className="ml-auto font-mono">{p.per_hour_kwh.toFixed(3)} kWh/h · {rs(p.per_hour_cost)}/h</span>
            </div>
          </div>
        </Section>
        </TabsContent>

        <TabsContent value="inputs" className="mt-4">
        <Section title="What the model is being fed"
          description="The six features behind the forecast, built from this moment's sensor readings."
          actions={<Chip tone="neutral">6 features</Chip>}>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {(detail?.inputs ?? []).map(i => (
            <div key={i.key} className="space-y-1.5 rounded-lg border p-3 transition-colors hover:bg-muted/40">
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-sm font-medium">{i.label}</span>
                <span className="font-mono text-sm tabular-nums">{i.value}</span>
              </div>
              <Progress value={(Math.abs(i.value) / maxIn) * 100} className="h-1" />
              <p className="text-xs text-muted-foreground">{i.unit}</p>
              <p className="text-xs text-muted-foreground/80">{i.note}</p>
            </div>
          ))}
          </div>
        </Section>
        </TabsContent>
      </Tabs>
    </div>
  )
}

function Big({ icon: Icon, label, value, unit, prefix, decimals, accent }: {
  icon: React.ElementType; label: string; value: number; unit?: string
  prefix?: string; decimals: number; accent: string
}) {
  return (
    <Card className="group relative overflow-hidden transition-all hover:-translate-y-0.5 hover:shadow-md">
      <span className="pointer-events-none absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-foreground/[0.07] to-transparent transition-transform duration-700 group-hover:translate-x-full" />
      <CardContent className="space-y-2">
        <div className="flex items-center gap-2">
          <span className={`grid size-7 place-items-center rounded-md bg-muted ${accent}`}><Icon className="size-3.5" /></span>
          <span className="text-xs font-medium text-muted-foreground">{label}</span>
        </div>
        <div className="flex items-baseline gap-1">
          {prefix && <span className="text-xl font-semibold">{prefix}</span>}
          <CountUp to={value} duration={0.7} decimals={decimals} className="font-mono text-2xl font-semibold tabular-nums" />
          {unit && <span className="text-xs text-muted-foreground">{unit}</span>}
        </div>
      </CardContent>
    </Card>
  )
}

const State = ({ icon: Icon, label, value, on }: { icon: React.ElementType; label: string; value: string; on: boolean }) => (
  <div className="flex items-center gap-3">
    <span className="grid size-8 place-items-center rounded-md bg-muted text-muted-foreground"><Icon className="size-4" /></span>
    <span className="text-sm text-muted-foreground">{label}</span>
    <Badge variant={on ? "default" : "secondary"} className="ml-auto">{value}</Badge>
  </div>
)
