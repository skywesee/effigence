import { useEffect, useRef, useState } from "react"
import { Area, AreaChart, ResponsiveContainer, YAxis } from "recharts"
import { Activity, Thermometer, Droplets, Sun, UserCheck, UserX, Zap } from "lucide-react"
import { Card, CardContent } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Ago } from "@/components/LiveDot"
import { usePoll } from "@/hooks/usePoll"
import type { LiveTick } from "@/hooks/useLive"
import { cn } from "@/lib/utils"

interface RecentPoint {
  t: string; clock: string; watts: number; raw_a: number; relay: string
  temp: number | null; humidity: number | null; light: number | null; motion: number | null
}

/**
 * The "right now" strip: live draw with a rolling trace, the energy counter
 * ticking up as it is measured, and each reading appearing as it arrives.
 */
export function LiveStrip({ tick, connected }: { tick: LiveTick; connected: boolean }) {
  const { data } = usePoll(
    () => fetch("/api/recent?seconds=180").then(r => r.json()) as Promise<{ points: RecentPoint[] }>,
    [], 2000)

  const pts = (data?.points ?? []).slice(-90)
  const l = tick.live

  // flash the energy counter whenever it grows
  const [bump, setBump] = useState(false)
  const prev = useRef(tick.today.kwh)
  useEffect(() => {
    if (tick.today.kwh > prev.current) { setBump(true); const id = setTimeout(() => setBump(false), 350); return () => clearTimeout(id) }
    prev.current = tick.today.kwh
  }, [tick.today.kwh])

  return (
    <Card className="overflow-hidden">
      <CardContent className="grid gap-5 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)_minmax(0,0.9fr)]">
        {/* drawing now + rolling trace */}
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <Activity className="size-3.5 text-muted-foreground" />
            <span className="text-xs font-medium text-muted-foreground">Drawing now</span>
            <Badge variant={connected ? "default" : "secondary"} className="ml-auto gap-1 px-1.5 py-0 text-[10px]">
              <span className={cn("size-1 rounded-full",
                connected ? "animate-pulse bg-primary-foreground" : "bg-muted-foreground")} />
              {connected ? "live" : "polling"}
            </Badge>
          </div>
          <p className="font-mono text-4xl font-semibold tabular-nums leading-none">
            {Math.round(l.watts)}<span className="ml-1.5 text-base text-muted-foreground">W</span>
          </p>
          <div className="h-12">
            {pts.length > 1 && (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={pts} margin={{ top: 2, bottom: 0, left: 0, right: 0 }}>
                  <defs>
                    <linearGradient id="gstrip" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--chart-1)" stopOpacity={0.45} />
                      <stop offset="100%" stopColor="var(--chart-1)" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <YAxis hide domain={[0, "dataMax"]} />
                  <Area dataKey="watts" type="monotone" stroke="var(--chart-1)" strokeWidth={1.5}
                    fill="url(#gstrip)" isAnimationActive={false} dot={false} />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
          <p className="text-xs text-muted-foreground">last 3 minutes, {pts.length} samples</p>
        </div>

        {/* energy accumulating */}
        <div className="space-y-2 lg:border-l lg:pl-5">
          <div className="flex items-center gap-2">
            <Zap className="size-3.5 text-muted-foreground" />
            <span className="text-xs font-medium text-muted-foreground">Measured today, adding up</span>
          </div>
          <p className={cn("font-mono text-3xl font-semibold tabular-nums leading-none transition-colors duration-300",
            bump && "text-primary")}>
            {tick.today.kwh.toFixed(5)}<span className="ml-1.5 text-sm text-muted-foreground">kWh</span>
          </p>
          <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted-foreground">
            <span>₹{tick.today.cost.toFixed(4)} so far</span>
            <span>{tick.today.co2.toFixed(4)} kg CO₂</span>
            <span>peak {Math.round(tick.today.peak_w)} W</span>
          </div>
          <div className="grid grid-cols-2 gap-2 pt-1">
            <Mini icon={Thermometer} v={`${l.temperature.toFixed(1)}°C`} />
            <Mini icon={Droplets} v={`${Math.round(l.humidity)}%`} />
            <Mini icon={Sun} v={`${l.light}`} />
            <Mini icon={l.motion ? UserCheck : UserX} v={l.motion ? "In" : "Empty"} />
          </div>
        </div>

        {/* readings as they land */}
        <div className="space-y-2 lg:border-l lg:pl-5">
          <div className="flex items-center gap-2">
            <span className="text-xs font-medium text-muted-foreground">Readings as they arrive</span>
            <Ago iso={l.timestamp} className="ml-auto" />
          </div>
          <ScrollArea className="h-[136px] rounded-md border">
            <div className="divide-y">
              {[...pts].reverse().slice(0, 40).map((p, i) => (
                <div key={p.t + i}
                  className={cn("flex items-center gap-2 px-2.5 py-1.5 text-xs tabular-nums",
                    i === 0 && "bg-primary/5")}>
                  <span className="font-mono text-muted-foreground">{p.clock}</span>
                  <span className="font-mono font-medium">{Math.round(p.watts)} W</span>
                  <span className="ml-auto font-mono text-muted-foreground">
                    {p.temp != null ? `${p.temp.toFixed(1)}°` : "—"}
                  </span>
                  <span className={cn("size-1.5 shrink-0 rounded-full",
                    p.motion ? "bg-primary" : "bg-muted-foreground/40")} />
                </div>
              ))}
              {!pts.length && <p className="p-3 text-xs text-muted-foreground">Waiting for samples…</p>}
            </div>
          </ScrollArea>
        </div>
      </CardContent>
    </Card>
  )
}

const Mini = ({ icon: Icon, v }: { icon: React.ElementType; v: string }) => (
  <div className="flex items-center gap-1.5 rounded-md bg-muted/50 px-2 py-1">
    <Icon className="size-3.5 text-muted-foreground" />
    <span className="font-mono text-xs font-medium tabular-nums">{v}</span>
  </div>
)
