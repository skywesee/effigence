import { useState } from "react"
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ComposedChart, Line, LineChart,
  PolarAngleAxis, RadialBar, RadialBarChart, XAxis, YAxis,
} from "recharts"
import { Activity, Clock, Flame, Gauge, IndianRupee, Percent, TrendingUp, Zap } from "lucide-react"
import { Card, CardContent } from "@/components/ui/card"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { PageHeader, Section, Group } from "@/components/layout/Page"
import { Chip } from "@/components/Chip"
import { ChartContainer, ChartTooltip, ChartTooltipContent, ChartLegend, ChartLegendContent, type ChartConfig } from "@/components/ui/chart"
import { Badge } from "@/components/ui/badge"
import { PeriodTabs } from "@/components/PeriodTabs"
import { Reveal } from "@/components/Reveal"
import CountUp from "@/components/CountUp"
import { Empty } from "./Overview"
import { api, type Period } from "@/lib/api"
import { usePoll } from "@/hooks/usePoll"
import { useLive } from "@/hooks/useLive"
import { clock, dur, rs, watts } from "@/lib/format"
import { cn } from "@/lib/utils"

const c1 = "var(--chart-1)", c2 = "var(--chart-2)", c3 = "var(--chart-3)"
const c4 = "var(--chart-4)", c6 = "var(--chart-6)"

const cumCfg = { cum_kwh: { label: "Energy used", color: c1 } } satisfies ChartConfig
const intervalCfg = { kwh: { label: "kWh", color: c1 } } satisfies ChartConfig
const powerCfg = { avg_w: { label: "Average W", color: c1 }, max_w: { label: "Peak W", color: c4 } } satisfies ChartConfig
const hourCfg = { kwh: { label: "kWh", color: c1 }, cost: { label: "Cost ₹", color: c2 } } satisfies ChartConfig
const occCfg = { occupied: { label: "Occupied %", color: c3 }, relay_on: { label: "Relay on %", color: c2 } } satisfies ChartConfig
const dayCfg = { kwh: { label: "kWh", color: c1 }, max_w: { label: "Peak W", color: c4 } } satisfies ChartConfig
const histCfg = { intervals: { label: "Intervals", color: c2 } } satisfies ChartConfig
const roomCfg = { temp: { label: "Temperature °C", color: c4 }, humidity: { label: "Humidity %", color: c6 } } satisfies ChartConfig
const ecoCfg = { value: { label: "Eco", color: c1 } } satisfies ChartConfig

export default function Analytics() {
  const [period, setPeriod] = useState<Period>("today")
  const { tick } = useLive()
  const { data: series } = usePoll(() => api.series(period), [period], 8000)
  const { data: stats } = usePoll(() => api.stats(period), [period], 15000)
  const { data: ov } = usePoll(() => api.overview(period), [period], 8000)

  const pts = series?.points ?? []
  const byHour = (stats?.by_hour ?? []).filter(h => h.kwh > 0 || h.avg_w > 0 || h.occupied > 0)
  const byDay = stats?.by_day ?? []
  const hist = stats?.histogram ?? []
  const fmtX = (v: string) => (v.length > 10 ? clock(v) : v.slice(5))

  // live totals for "today", otherwise the period figures
  const live = period === "today" && tick ? tick.today : null
  const totalKwh = live?.kwh ?? ov?.measured.kwh ?? 0
  const totalCost = live?.cost ?? ov?.measured.cost ?? 0
  const peakW = live?.peak_w ?? ov?.measured.peak_w ?? 0
  const hours = live?.hours ?? ov?.measured.hours ?? 0
  const avgW = hours > 0 ? (totalKwh * 1000) / hours : 0
  const occAvg = byHour.length ? byHour.reduce((s, h) => s + h.occupied, 0) / byHour.length : 0
  const dutyAvg = byHour.length ? byHour.reduce((s, h) => s + h.relay_on, 0) / byHour.length : 0

  return (
    <div className="space-y-5">
      <PageHeader title="Analytics" description="Everything here is integrated from the real sensor log.">
        {!!live && <Chip tone="green">today updates live</Chip>}
        <PeriodTabs value={period} onChange={setPeriod} />
      </PageHeader>

      <Reveal>
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
          <Kpi icon={Zap} label="Energy" value={totalKwh} unit="kWh" dec={4} live={!!live} />
          <Kpi icon={IndianRupee} label="Cost" value={totalCost} prefix="₹" dec={2} live={!!live} />
          <Kpi icon={Flame} label="Peak draw" value={peakW} unit="W" dec={0} />
          <Kpi icon={Activity} label="Average draw" value={avgW} unit="W" dec={1} />
          <Kpi icon={Clock} label="Measured" value={hours} unit="h" dec={2} />
          <Kpi icon={Percent} label="Occupied" value={occAvg} unit="%" dec={0} />
        </div>
      </Reveal>

      <Tabs defaultValue="usage">
        <TabsList>
          <TabsTrigger value="usage">Usage</TabsTrigger>
          <TabsTrigger value="power">Power</TabsTrigger>
          <TabsTrigger value="patterns">Patterns</TabsTrigger>
          <TabsTrigger value="room">Room</TabsTrigger>
        </TabsList>

        {/* ---- how much, and what it cost ---- */}
        <TabsContent value="usage" className="mt-4 space-y-4">
          <Section title="Energy used, running total"
            description="Builds up through the period as power is drawn."
            actions={live ? <Chip tone="green">live</Chip> : undefined}>
            {pts.length < 2 ? <Empty note="Not enough history yet." /> : (
              <ChartContainer config={cumCfg} className="h-[260px] w-full">
                <AreaChart data={pts} margin={{ left: 4, right: 8, top: 8 }}>
                  <defs>
                    <linearGradient id="gcum" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor={c1} stopOpacity={0.35} />
                      <stop offset="100%" stopColor={c1} stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid vertical={false} strokeDasharray="3 3" />
                  <XAxis dataKey="t" tickLine={false} axisLine={false} tickMargin={8} minTickGap={32} tickFormatter={fmtX} />
                  <YAxis tickLine={false} axisLine={false} width={56} tickFormatter={(v: number) => v.toFixed(3)} />
                  <ChartTooltip content={<ChartTooltipContent indicator="line" />} />
                  <ChartLegend content={<ChartLegendContent />} />
                  <Area dataKey="cum_kwh" type="monotone" stroke={c1} strokeWidth={2} fill="url(#gcum)" />
                </AreaChart>
              </ChartContainer>
            )}
          </Section>
          <Group cols={2}>
        <Chart title="Energy per interval" desc="How much was used in each slice." empty={pts.length < 2}>
          <ChartContainer config={intervalCfg} className="h-[220px] w-full">
            <BarChart data={pts} margin={{ left: 4, right: 8, top: 8 }}>
              <CartesianGrid vertical={false} strokeDasharray="3 3" />
              <XAxis dataKey="t" tickLine={false} axisLine={false} tickMargin={8} minTickGap={28} tickFormatter={fmtX} />
              <YAxis tickLine={false} axisLine={false} width={56} tickFormatter={(v: number) => v.toFixed(3)} />
              <ChartTooltip content={<ChartTooltipContent indicator="dot" />} />
              <ChartLegend content={<ChartLegendContent />} />
              <Bar dataKey="kwh" fill={c1} radius={[3, 3, 0, 0]} />
            </BarChart>
          </ChartContainer>
        </Chart>
        <Chart title="Cost by hour" desc={`Priced at ₹${stats?.tariff ?? 6} a unit.`} empty={!byHour.length}>
          <ChartContainer config={hourCfg} className="h-[220px] w-full">
            <BarChart data={byHour} margin={{ left: 4, right: 8, top: 8 }}>
              <CartesianGrid vertical={false} strokeDasharray="3 3" />
              <XAxis dataKey="label" tickLine={false} axisLine={false} tickMargin={8} />
              <YAxis tickLine={false} axisLine={false} width={52} tickFormatter={(v: number) => "₹" + v.toFixed(2)} />
              <ChartTooltip content={<ChartTooltipContent indicator="dot" />} />
              <ChartLegend content={<ChartLegendContent />} />
              <Bar dataKey="cost" fill={c2} radius={[3, 3, 0, 0]} />
            </BarChart>
          </ChartContainer>
        </Chart>
          </Group>
        <Chart title="Energy by hour of day" desc="Which hours actually consume." empty={!byHour.length}>
          <ChartContainer config={hourCfg} className="h-[220px] w-full">
            <BarChart data={byHour} margin={{ left: 4, right: 8, top: 8 }}>
              <CartesianGrid vertical={false} strokeDasharray="3 3" />
              <XAxis dataKey="label" tickLine={false} axisLine={false} tickMargin={8} />
              <YAxis tickLine={false} axisLine={false} width={56} tickFormatter={(v: number) => v.toFixed(3)} />
              <ChartTooltip content={<ChartTooltipContent indicator="dot" />} />
              <Bar dataKey="kwh" radius={[3, 3, 0, 0]}>
                {byHour.map((h, i) => (
                  <Cell key={i} fill={h.hour >= 18 && h.hour <= 21 ? c4 : c1} />
                ))}
              </Bar>
            </BarChart>
          </ChartContainer>
          <p className="px-6 pb-4 text-xs text-muted-foreground">Amber bars fall inside peak tariff hours (18:00–22:00).</p>
        </Chart>
        </TabsContent>

        {/* ---- how hard it draws ---- */}
        <TabsContent value="power" className="mt-4 space-y-4">
          <Group cols={2}>
        <Chart title="Average vs peak draw" desc="Bars are the average, the line is the peak." empty={pts.length < 2}>
          <ChartContainer config={powerCfg} className="h-[220px] w-full">
            <ComposedChart data={pts} margin={{ left: 4, right: 8, top: 8 }}>
              <CartesianGrid vertical={false} strokeDasharray="3 3" />
              <XAxis dataKey="t" tickLine={false} axisLine={false} tickMargin={8} minTickGap={28} tickFormatter={fmtX} />
              <YAxis tickLine={false} axisLine={false} width={44} />
              <ChartTooltip content={<ChartTooltipContent indicator="line" />} />
              <ChartLegend content={<ChartLegendContent />} />
              <Bar dataKey="avg_w" fill={c1} radius={[3, 3, 0, 0]} />
              <Line dataKey="max_w" type="monotone" stroke={c4} strokeWidth={2} dot={false} />
            </ComposedChart>
          </ChartContainer>
        </Chart>
        <Chart title="How often it draws what" desc="Count of 5-minute intervals in each power band." empty={!hist.length}>
          <ChartContainer config={histCfg} className="h-[220px] w-full">
            <BarChart data={hist} layout="vertical" margin={{ left: 12, right: 12, top: 8 }}>
              <CartesianGrid horizontal={false} strokeDasharray="3 3" />
              <XAxis type="number" tickLine={false} axisLine={false} />
              <YAxis type="category" dataKey="range" tickLine={false} axisLine={false} width={64}
                tickFormatter={(v: string) => `${v} W`} />
              <ChartTooltip content={<ChartTooltipContent indicator="dot" />} />
              <ChartLegend content={<ChartLegendContent />} />
              <Bar dataKey="intervals" fill={c2} radius={[0, 3, 3, 0]} />
            </BarChart>
          </ChartContainer>
        </Chart>
          </Group>
      {/* radial summary */}
      <div className="grid gap-4 sm:grid-cols-3">
        <Dial label="Eco score" value={tick?.eco ?? 0} max={100} suffix="/100" />
        <Dial label="Relay duty" value={Math.round(dutyAvg)} max={100} suffix="% of the time on" />
        <Dial label="Occupancy" value={Math.round(occAvg)} max={100} suffix="% of the time in" />
      </div>
        </TabsContent>

        {/* ---- when, and how often ---- */}
        <TabsContent value="patterns" className="mt-4 space-y-4">
          <Group cols={2}>
        <Chart title="Occupancy and relay duty" desc="Share of each hour occupied, and with the relay closed." empty={!byHour.length}>
          <ChartContainer config={occCfg} className="h-[220px] w-full">
            <AreaChart data={byHour} margin={{ left: 4, right: 8, top: 8 }}>
              <CartesianGrid vertical={false} strokeDasharray="3 3" />
              <XAxis dataKey="label" tickLine={false} axisLine={false} tickMargin={8} />
              <YAxis tickLine={false} axisLine={false} width={44} domain={[0, 100]} tickFormatter={(v: number) => `${v}%`} />
              <ChartTooltip content={<ChartTooltipContent indicator="line" />} />
              <ChartLegend content={<ChartLegendContent />} />
              <Area dataKey="relay_on" type="monotone" stroke={c2} fill={c2} fillOpacity={0.15} strokeWidth={2} />
              <Area dataKey="occupied" type="monotone" stroke={c3} fill={c3} fillOpacity={0.2} strokeWidth={2} />
            </AreaChart>
          </ChartContainer>
        </Chart>
        <Chart title="Day by day" desc="Total energy and peak draw per day." empty={!byDay.length}>
          <ChartContainer config={dayCfg} className="h-[220px] w-full">
            <ComposedChart data={byDay} margin={{ left: 4, right: 8, top: 8 }}>
              <CartesianGrid vertical={false} strokeDasharray="3 3" />
              <XAxis dataKey="label" tickLine={false} axisLine={false} tickMargin={8} />
              <YAxis tickLine={false} axisLine={false} width={56} tickFormatter={(v: number) => v.toFixed(3)} />
              <ChartTooltip content={<ChartTooltipContent indicator="dot" />} />
              <ChartLegend content={<ChartLegendContent />} />
              <Bar dataKey="kwh" fill={c1} radius={[3, 3, 0, 0]} />
            </ComposedChart>
          </ChartContainer>
        </Chart>
          </Group>
        </TabsContent>

        {/* ---- the environment behind it ---- */}
        <TabsContent value="room" className="mt-4 space-y-4">
        <Chart title="Room conditions" desc="Temperature and humidity across the period." empty={pts.length < 2}>
          <ChartContainer config={roomCfg} className="h-[220px] w-full">
            <LineChart data={pts} margin={{ left: 4, right: 8, top: 8 }}>
              <CartesianGrid vertical={false} strokeDasharray="3 3" />
              <XAxis dataKey="t" tickLine={false} axisLine={false} tickMargin={8} minTickGap={28} tickFormatter={fmtX} />
              <YAxis tickLine={false} axisLine={false} width={44} />
              <ChartTooltip content={<ChartTooltipContent indicator="line" />} />
              <ChartLegend content={<ChartLegendContent />} />
              <Line dataKey="temp" type="monotone" stroke={c4} strokeWidth={2} dot={false} connectNulls />
              <Line dataKey="humidity" type="monotone" stroke={c6} strokeWidth={2} dot={false} connectNulls />
            </LineChart>
          </ChartContainer>
        </Chart>
        </TabsContent>
      </Tabs>
    </div>
  )
}

function Chart({ title, desc, empty, actions, children }: {
  title: string; desc: string; empty?: boolean; actions?: React.ReactNode; children: React.ReactNode
}) {
  return (
    <Section title={title} description={desc} actions={actions}>
      {empty ? <Empty note="Not enough history yet." /> : children}
    </Section>
  )
}

function Kpi({ icon: Icon, label, value, unit, prefix, dec, live }: {
  icon: React.ElementType; label: string; value: number; unit?: string
  prefix?: string; dec: number; live?: boolean
}) {
  return (
    <Card className="transition-all hover:-translate-y-0.5 hover:shadow-md">
      <CardContent className="space-y-1.5">
        <div className="flex items-center gap-2">
          <Icon className="size-3.5 text-muted-foreground" />
          <span className="text-xs text-muted-foreground">{label}</span>
          {live && <span className="ml-auto size-1.5 animate-pulse rounded-full bg-primary" />}
        </div>
        <p className="flex items-baseline gap-1">
          {prefix && <span className="text-sm font-semibold">{prefix}</span>}
          <CountUp to={value} duration={0.6} decimals={dec} className="font-mono text-lg font-semibold tabular-nums" />
          {unit && <span className="text-xs text-muted-foreground">{unit}</span>}
        </p>
      </CardContent>
    </Card>
  )
}

function Dial({ label, value, max, suffix }: { label: string; value: number; max: number; suffix: string }) {
  const data = [{ name: label, value, fill: c1 }]
  return (
    <Section title={label}>
      <div className="flex items-center gap-4">
        <ChartContainer config={ecoCfg} className="aspect-square h-[120px]">
          <RadialBarChart data={data} startAngle={90} endAngle={-270} innerRadius={42} outerRadius={58}>
            <PolarAngleAxis type="number" domain={[0, max]} tick={false} />
            <RadialBar dataKey="value" cornerRadius={8} background />
          </RadialBarChart>
        </ChartContainer>
        <div>
          <p className="font-mono text-3xl font-semibold tabular-nums">{value}</p>
          <p className={cn("text-xs text-muted-foreground")}>{suffix}</p>
        </div>
      </div>
    </Section>
  )
}
