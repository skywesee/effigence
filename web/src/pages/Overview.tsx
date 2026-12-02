import { useState } from "react"
import { Area, AreaChart, CartesianGrid, XAxis, YAxis } from "recharts"
import {
  ArrowRight, Brain, Gauge, IndianRupee, Leaf, Thermometer, Droplets, Sun,
  UserCheck, UserX, Zap, Flame, Lightbulb, Plug,
} from "lucide-react"
import { Link } from "react-router-dom"
import { Card, CardContent } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart"
import { Skeleton } from "@/components/ui/skeleton"
import { PageHeader, Section, Group, Figure } from "@/components/layout/Page"
import { Chip, conditionChips } from "@/components/Chip"
import { StatCard } from "@/components/StatCard"
import { PeriodTabs } from "@/components/PeriodTabs"
import { LiveStrip } from "@/components/LiveStrip"
import { Ago } from "@/components/LiveDot"
import { api, type Period } from "@/lib/api"
import { usePoll } from "@/hooks/usePoll"
import { useLive } from "@/hooks/useLive"
import { clock, dur, rs, watts } from "@/lib/format"

const cfg = {
  cum_cost: { label: "Cost so far", color: "var(--chart-1)" },
  cum_kwh: { label: "Energy so far", color: "var(--chart-1)" },
  avg_w: { label: "Average draw", color: "var(--chart-2)" },
} satisfies ChartConfig

const METRIC = {
  cost: { key: "cum_cost", title: "Cost", fmt: (v: number) => "₹" + v.toFixed(v < 1 ? 3 : 2) },
  kwh: { key: "cum_kwh", title: "Energy", fmt: (v: number) => v.toFixed(4) },
  power: { key: "avg_w", title: "Power", fmt: (v: number) => Math.round(v) + " W" },
} as const

export default function Overview() {
  const [tab, setTab] = useState("now")
  const [period, setPeriod] = useState<Period>("today")
  const [metric, setMetric] = useState<keyof typeof METRIC>("cost")
  const { tick, connected } = useLive()
  const { data, loading } = usePoll(() => api.overview(period), [period], 6000)
  const { data: series } = usePoll(() => api.series(period), [period], 10000)
  const { data: events } = usePoll(() => api.events(), [], 8000)

  if (loading && !data) return <Loading />
  if (!data || !tick) return null

  const live = tick.live
  const pred = tick.prediction
  const measured = period === "today" ? { ...data.measured, ...tick.today } : data.measured
  const pts = series?.points ?? []

  return (
    <div className="space-y-5">
      <PageHeader title="Your home" description={data.message}>
        <Chip icon={connected ? Zap : undefined} tone={connected ? "green" : "neutral"}>
          {connected ? "streaming" : "polling"}
        </Chip>
        <Ago iso={live.timestamp} />
      </PageHeader>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="now">Right now</TabsTrigger>
          <TabsTrigger value="usage">Usage</TabsTrigger>
          <TabsTrigger value="activity">Activity</TabsTrigger>
        </TabsList>

        {/* ---------------- RIGHT NOW: everything live, nothing historical --- */}
        <TabsContent value="now" className="mt-4 space-y-4">
          <LiveStrip tick={tick} connected={connected} />

          <Group cols={2}>
            <Section title="The room" description="What the sensors report"
              actions={<Ago iso={live.timestamp} />}>
              <div className="mb-3 flex flex-wrap gap-1.5">
                {conditionChips(live).map(c => <Chip key={c.key} tone={c.tone}>{c.text}</Chip>)}
              </div>
              <div className="space-y-2.5">
                <Reading icon={Thermometer} label="Temperature" value={`${live.temperature.toFixed(1)} °C`} />
                <Reading icon={Droplets} label="Humidity" value={`${Math.round(live.humidity)} %`} />
                <Reading icon={Sun} label="Light sensor" value={String(live.light)} />
                <Reading icon={live.motion ? UserCheck : UserX} label="Occupancy"
                  value={live.motion ? "Someone's in" : "Empty"} />
              </div>
            </Section>

            <Section title="What's drawing" description="Measured at the boards">
              <div className="mb-3 flex flex-wrap gap-1.5">
                <Chip icon={Plug} tone={live.relay === "ON" ? "green" : "neutral"}>Relay {live.relay}</Chip>
                <Chip icon={Lightbulb} tone={live.light_on ? "amber" : "neutral"}>
                  Light {live.light_on ? "on" : "off"}
                </Chip>
                <Chip tone="neutral">zero at {live.acs_offset_a.toFixed(2)} A</Chip>
              </div>
              <div className="space-y-2.5">
                <Reading icon={Zap} label="Drawing now" value={watts(live.watts)} />
                <Reading icon={Plug} label="Smart socket" value={watts(live.socket_w)} />
                <Reading icon={Lightbulb} label="Smart light" value={live.light_on ? "on · not metered" : "off"} />
                <Reading icon={Gauge} label="Raw current" value={`${live.raw_current.toFixed(3)} A`} />
              </div>
            </Section>
          </Group>

          <Section title="Forecast" description={`${pred.model}, for the whole home`}
            actions={<Button asChild variant="ghost" size="sm">
              <Link to="/prediction">See why <ArrowRight className="size-4" /></Link>
            </Button>}>
            <div className="mb-3 flex flex-wrap gap-1.5">
              <Chip icon={pred.occupied ? UserCheck : UserX} tone={pred.occupied ? "green" : "neutral"}>
                {pred.occupied ? "room occupied" : "room empty"}
              </Chip>
              <Chip icon={Brain} tone="violet">{pred.decision || "no decision yet"}</Chip>
            </div>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <Figure label="Today" value={`${pred.daily_kwh.toFixed(2)} kWh`} />
              <Figure label="Cost" value={rs(pred.daily_cost)} />
              <Figure label="Carbon" value={`${pred.daily_co2.toFixed(2)} kg`} />
              <Figure label="A month at this rate" value={rs(pred.monthly_cost)} tone="muted" />
            </div>
          </Section>
        </TabsContent>

        {/* ---------------- USAGE: measured history; period lives here ------- */}
        <TabsContent value="usage" className="mt-4 space-y-4">
          <Section title="Measured totals"
            description="Integrated from real power readings"
            actions={<PeriodTabs value={period} onChange={setPeriod} />}>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <StatCard label="Energy" value={measured.kwh} unit="kWh" decimals={4} icon={Zap}
                hint={`over ${dur(measured.hours)}`} live={period === "today"} />
              <StatCard label="Cost" value={measured.cost} prefix="₹" decimals={2} icon={IndianRupee}
                hint={`at ${rs(data.tariff)}/unit`} accent="text-blue-500" />
              <StatCard label="Carbon" value={measured.co2} unit="kg" decimals={3} icon={Leaf}
                hint={`${(measured.trees ?? 0).toFixed(3)} tree-months`} accent="text-emerald-500" />
              <StatCard label="Eco score" value={tick.eco} unit="/100" decimals={0} icon={Gauge}
                hint={data.peak_now ? `peak until ${data.peak_hi}:00` : "off-peak"} accent="text-violet-500" />
            </div>
          </Section>

          <Section title={`${METRIC[metric].title} over time`}
            description={`Peak draw ${watts(measured.peak_w ?? 0)}`}
            actions={
              <Select value={metric} onValueChange={v => setMetric(v as keyof typeof METRIC)}>
                <SelectTrigger className="h-8 w-[120px]" aria-label="Metric"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="cost">Cost</SelectItem>
                  <SelectItem value="kwh">Energy</SelectItem>
                  <SelectItem value="power">Power</SelectItem>
                </SelectContent>
              </Select>
            }>
            {pts.length < 2 ? <Empty note="Not enough history yet." /> : (
              <ChartContainer config={cfg} className="h-[260px] w-full">
                <AreaChart data={pts} margin={{ left: 4, right: 8, top: 8 }}>
                  <defs>
                    <linearGradient id="gcost" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--chart-1)" stopOpacity={0.35} />
                      <stop offset="100%" stopColor="var(--chart-1)" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid vertical={false} strokeDasharray="3 3" />
                  <XAxis dataKey="t" tickLine={false} axisLine={false} tickMargin={8} minTickGap={32}
                    tickFormatter={(v: string) => (v.length > 10 ? clock(v) : v.slice(5))} />
                  <YAxis tickLine={false} axisLine={false} width={56} tickFormatter={METRIC[metric].fmt} />
                  <ChartTooltip content={<ChartTooltipContent indicator="line" />} />
                  <Area dataKey={METRIC[metric].key} type="monotone" stroke="var(--chart-1)"
                    strokeWidth={2} fill="url(#gcost)" />
                </AreaChart>
              </ChartContainer>
            )}
          </Section>

          <Section title="Where it goes" description="Only the socket is metered">
            <div className="grid gap-3 sm:grid-cols-3">
              <Figure label="Smart socket" value={watts(live.socket_w)} sub="metered" />
              <Figure label="Smart light" value={live.light_on ? "on" : "off"} sub="not metered" tone="muted" />
              <Figure label="Rest of the home" value={`${pred.daily_kwh.toFixed(2)} kWh/day`} sub="modelled" tone="muted" />
            </div>
          </Section>
        </TabsContent>

        {/* ---------------- ACTIVITY: the event log --------------------------- */}
        <TabsContent value="activity" className="mt-4">
          <Section title="What just happened" description="Occupancy and automation changes, newest first" dense>
            <div className="divide-y">
              {!events?.length && <div className="p-4"><Empty note="No events logged yet." /></div>}
              {events?.slice(0, 25).map((e, i) => (
                <div key={i} className="flex items-start gap-3 px-4 py-3 transition-colors hover:bg-muted/50">
                  <Chip icon={e.occupied ? UserCheck : UserX} tone={e.occupied ? "green" : "neutral"}>
                    {e.occupied ? "occupied" : "empty"}
                  </Chip>
                  <p className="min-w-0 flex-1 text-sm text-muted-foreground">{e.message}</p>
                  <span className="shrink-0 font-mono text-xs text-muted-foreground">{clock(e.timestamp)}</span>
                </div>
              ))}
            </div>
          </Section>
        </TabsContent>
      </Tabs>
    </div>
  )
}

function Reading({ icon: Icon, label, value }: { icon: React.ElementType; label: string; value: string }) {
  return (
    <div className="flex items-center gap-3">
      <span className="grid size-8 shrink-0 place-items-center rounded-md bg-muted text-muted-foreground">
        <Icon className="size-4" />
      </span>
      <span className="text-sm text-muted-foreground">{label}</span>
      <span className="ml-auto font-mono text-sm font-medium tabular-nums">{value}</span>
    </div>
  )
}

export const Empty = ({ note }: { note: string }) => (
  <div className="grid place-items-center gap-1 py-10 text-center">
    <p className="text-sm text-muted-foreground">{note}</p>
  </div>
)

function Loading() {
  return (
    <div className="space-y-5">
      <Skeleton className="h-9 w-64" />
      <Skeleton className="h-10 w-72" />
      <Skeleton className="h-40" />
      <div className="grid gap-4 lg:grid-cols-2"><Skeleton className="h-52" /><Skeleton className="h-52" /></div>
    </div>
  )
}
