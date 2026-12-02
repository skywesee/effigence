import { Area, AreaChart, CartesianGrid, ResponsiveContainer, XAxis, YAxis } from "recharts"
import { Activity, Thermometer, Droplets, Sun, Radar, Power, Lightbulb, Gauge } from "lucide-react"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart"
import { Skeleton } from "@/components/ui/skeleton"
import { Ago } from "@/components/LiveDot"
import { Empty } from "./Overview"
import { useLive } from "@/hooks/useLive"
import { usePoll } from "@/hooks/usePoll"
import { cn } from "@/lib/utils"

const cfg = { watts: { label: "Draw (W)", color: "var(--chart-1)" } } satisfies ChartConfig

interface RecentPoint {
  t: string; clock: string; watts: number; raw_a: number; relay: string
  temp: number | null; humidity: number | null; light: number | null; motion: number | null
}

export default function Live() {
  const { tick, connected } = useLive()
  // 1 Hz raw samples — refreshed often so the trace keeps sliding
  const { data: recent } = usePoll(
    () => fetch("/api/recent?seconds=300").then(r => r.json()) as Promise<{ points: RecentPoint[]; offset_a: number; sample_rate_hz: number }>,
    [], 3000)

  if (!tick) return <div className="space-y-4"><Skeleton className="h-9 w-48" /><Skeleton className="h-72" /></div>
  const l = tick.live
  const pts = recent?.points ?? []

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight">Live readings</h2>
          <p className="text-sm text-muted-foreground">
            Straight from the ESP32 boards, {recent ? `about ${recent.sample_rate_hz} samples a second` : "streaming"}.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Ago iso={l.timestamp} />
          <Badge variant={connected ? "default" : "secondary"} className="gap-1.5">
            <span className={connected ? "size-1.5 animate-pulse rounded-full bg-emerald-400" : "size-1.5 rounded-full bg-muted-foreground"} />
            {connected ? "streaming" : "polling"}
          </Badge>
        </div>
      </div>

      {/* big live number */}
      <Card className="overflow-hidden">
        <CardContent className="flex flex-wrap items-end gap-x-10 gap-y-4">
          <div>
            <p className="text-xs font-medium text-muted-foreground">Drawing right now</p>
            <p className="font-mono text-5xl font-semibold tabular-nums leading-none">
              {Math.round(l.watts)}<span className="ml-2 text-xl text-muted-foreground">W</span>
            </p>
          </div>
          <Split label="Socket" value={`${Math.round(l.socket_w)} W`} sub="metered" />
          <Split label="Light" value={l.light_on ? "ON" : "OFF"} sub="not metered" />
          <Split label="Raw sensor" value={`${l.raw_current.toFixed(3)} A`} sub={`zero at ${l.acs_offset_a.toFixed(2)} A`} />
          <div className="ml-auto flex gap-2">
            <Badge variant={l.relay === "ON" ? "default" : "secondary"} className="gap-1"><Power className="size-3" />Relay {l.relay}</Badge>
            <Badge variant={l.light_on ? "default" : "secondary"} className="gap-1"><Lightbulb className="size-3" />Light {l.light_on ? "ON" : "OFF"}</Badge>
          </div>
        </CardContent>
      </Card>

      {/* rolling 1 Hz trace */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Last 5 minutes</CardTitle>
          <CardDescription>Every sample as it arrived, offset-corrected.</CardDescription>
        </CardHeader>
        <CardContent>
          {pts.length < 2 ? <Empty note="Waiting for samples…" /> : (
            <ChartContainer config={cfg} className="h-[240px] w-full">
              <ResponsiveContainer>
                <AreaChart data={pts} margin={{ left: 4, right: 8, top: 8 }}>
                  <defs>
                    <linearGradient id="glive" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--color-watts)" stopOpacity={0.35} />
                      <stop offset="100%" stopColor="var(--color-watts)" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid vertical={false} strokeDasharray="3 3" />
                  <XAxis dataKey="clock" tickLine={false} axisLine={false} tickMargin={8} minTickGap={48}
                    tickFormatter={(v: string) => v.slice(0, 5)} />
                  <YAxis tickLine={false} axisLine={false} width={44} />
                  <ChartTooltip content={<ChartTooltipContent indicator="line" />} />
                  <Area dataKey="watts" type="monotone" stroke="var(--color-watts)"
                    strokeWidth={1.8} fill="url(#glive)" isAnimationActive={false} dot={false} />
                </AreaChart>
              </ResponsiveContainer>
            </ChartContainer>
          )}
        </CardContent>
      </Card>

      {/* every raw reading */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Gauge1 icon={Thermometer} label="Temperature" value={l.temperature.toFixed(1)} unit="°C" accent="text-amber-500" />
        <Gauge1 icon={Droplets} label="Humidity" value={Math.round(l.humidity).toString()} unit="%" accent="text-blue-500" />
        <Gauge1 icon={Sun} label="Light sensor" value={String(l.light)} unit={l.light < 1500 ? "dark" : "bright"} accent="text-violet-500" />
        <Gauge1 icon={Radar} label="Motion" value={l.motion ? "Detected" : "None"} unit={l.motion ? "occupied" : "empty"} accent="text-emerald-500" />
        <Gauge1 icon={Activity} label="Current" value={l.raw_current.toFixed(3)} unit="A raw" accent="text-primary" />
        <Gauge1 icon={Gauge} label="Eco score" value={String(tick.eco)} unit="/100" accent="text-primary" />
      </div>

      <Card>
        <CardHeader><CardTitle className="text-base">Today so far</CardTitle></CardHeader>
        <CardContent className="flex flex-wrap gap-x-10 gap-y-3">
          <Split label="Energy" value={`${tick.today.kwh.toFixed(4)} kWh`} sub={`over ${tick.today.hours} h`} />
          <Split label="Cost" value={`₹${tick.today.cost.toFixed(2)}`} sub={`at ₹${tick.tariff}/unit`} />
          <Split label="Carbon" value={`${tick.today.co2.toFixed(3)} kg`} sub="CO₂" />
          <Split label="Peak draw" value={`${Math.round(tick.today.peak_w)} W`} sub="highest today" />
        </CardContent>
      </Card>
    </div>
  )
}

const Split = ({ label, value, sub }: { label: string; value: string; sub?: string }) => (
  <div>
    <p className="text-xs text-muted-foreground">{label}</p>
    <p className="font-mono text-xl font-semibold tabular-nums">{value}</p>
    {sub && <p className="text-xs text-muted-foreground">{sub}</p>}
  </div>
)

function Gauge1({ icon: Icon, label, value, unit, accent }: {
  icon: React.ElementType; label: string; value: string; unit: string; accent: string
}) {
  return (
    <Card className="transition-all hover:-translate-y-0.5 hover:shadow-md">
      <CardContent className="flex items-center gap-3">
        <span className={cn("grid size-10 place-items-center rounded-lg bg-muted", accent)}>
          <Icon className="size-5" />
        </span>
        <div className="min-w-0">
          <p className="text-xs text-muted-foreground">{label}</p>
          <p className="font-mono text-xl font-semibold tabular-nums">
            {value}<span className="ml-1.5 text-xs font-normal text-muted-foreground">{unit}</span>
          </p>
        </div>
      </CardContent>
    </Card>
  )
}
