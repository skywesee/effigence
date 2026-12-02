import { Bar, BarChart, CartesianGrid, PolarAngleAxis, RadialBar, RadialBarChart, XAxis, YAxis } from "recharts"
import { Award, Check, Leaf, TrendingUp, X, Zap } from "lucide-react"
import { Progress } from "@/components/ui/progress"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart"
import { PageHeader, Section, Group, Figure } from "@/components/layout/Page"
import { Chip } from "@/components/Chip"
import { Empty } from "./Overview"
import { api } from "@/lib/api"
import { usePoll } from "@/hooks/usePoll"
import { cn } from "@/lib/utils"

const ringCfg = { score: { label: "Eco score", color: "var(--chart-1)" } } satisfies ChartConfig
const histCfg = { score: { label: "Daily score", color: "var(--chart-1)" } } satisfies ChartConfig

export default function Eco() {
  const { data } = usePoll(() => api.eco(), [], 6000)
  if (!data) return <div className="space-y-4"><Skeleton className="h-9 w-48" /><Skeleton className="h-64" /></div>

  const { score, checks, stats, milestones } = data
  const lost = checks.filter(c => c.failed)
  const tone = score >= 90 ? "green" : score >= 75 ? "blue" : score >= 50 ? "amber" : "rose"

  return (
    <div className="space-y-5">
      <PageHeader title="Eco score" description="How tidily your home is running, and why.">
        <Chip icon={Leaf} tone={tone}>{data.band}</Chip>
        <Chip icon={Award} tone="violet">{data.earned} of {milestones.length} badges</Chip>
      </PageHeader>

      <Tabs defaultValue="score">
        <TabsList>
          <TabsTrigger value="score">Score</TabsTrigger>
          <TabsTrigger value="trend">Trend</TabsTrigger>
          <TabsTrigger value="badges">Badges</TabsTrigger>
        </TabsList>

        <TabsContent value="score" className="mt-4 space-y-4">
          <Group cols={2}>
            <Section title="Right now">
              <div className="flex items-center gap-5">
                <ChartContainer config={ringCfg} className="aspect-square h-[150px] shrink-0">
                  <RadialBarChart data={[{ name: "score", score, fill: "var(--chart-1)" }]}
                    startAngle={90} endAngle={-270} innerRadius={54} outerRadius={74}>
                    <PolarAngleAxis type="number" domain={[0, 100]} tick={false} />
                    <RadialBar dataKey="score" cornerRadius={10} background />
                  </RadialBarChart>
                </ChartContainer>
                <div>
                  <p className="font-mono text-5xl font-semibold tabular-nums leading-none">{score}</p>
                  <p className="mt-1 text-sm text-muted-foreground">out of 100 · {data.band}</p>
                  <p className="mt-3 text-xs text-muted-foreground">
                    {lost.length
                      ? `${lost.reduce((s, c) => s + c.cost, 0)} points lost to ${lost.length} issue${lost.length > 1 ? "s" : ""}.`
                      : "Nothing is being wasted right now."}
                  </p>
                </div>
              </div>
            </Section>

            <Section title="Why" description="Each check, and what it costs when it fails.">
              <div className="space-y-2">
                {checks.map(c => (
                  <div key={c.id} className={cn("flex items-start gap-3 rounded-lg border p-3",
                    c.failed && "border-rose-500/30 bg-rose-500/5")}>
                    <span className={cn("mt-0.5 grid size-6 shrink-0 place-items-center rounded-full",
                      c.failed ? "bg-rose-500/15 text-rose-600 dark:text-rose-400"
                               : "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400")}>
                      {c.failed ? <X className="size-3.5" /> : <Check className="size-3.5" />}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium">{c.label}</p>
                      <p className="text-xs text-muted-foreground">{c.detail}</p>
                    </div>
                    <Chip tone={c.failed ? "rose" : "green"}>{c.failed ? `−${c.cost}` : "ok"}</Chip>
                  </div>
                ))}
              </div>
            </Section>
          </Group>

          <Section title="What it's based on" description="Measured, not estimated.">
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <Figure label="Tidy intervals" value={`${stats.clean_pct}%`}
                sub={`${stats.clean_intervals} of ${stats.intervals}`} />
              <Figure label="Energy measured" value={`${stats.total_kwh.toFixed(4)} kWh`} />
              <Figure label="Hours watched" value={`${stats.hours}`} />
              <Figure label="Days of history" value={`${stats.days}`} tone="muted" />
            </div>
          </Section>
        </TabsContent>

        <TabsContent value="trend" className="mt-4 space-y-4">
          <Section title="Daily score" description="Averaged across every interval that day."
            actions={<Chip icon={TrendingUp} tone="neutral">{data.history.length} days</Chip>}>
            {data.history.length < 1 ? <Empty note="No history yet." /> : (
              <ChartContainer config={histCfg} className="h-[240px] w-full">
                <BarChart data={data.history} margin={{ left: 4, right: 8, top: 8 }}>
                  <CartesianGrid vertical={false} strokeDasharray="3 3" />
                  <XAxis dataKey="label" tickLine={false} axisLine={false} tickMargin={8} />
                  <YAxis tickLine={false} axisLine={false} width={36} domain={[0, 100]} />
                  <ChartTooltip content={<ChartTooltipContent indicator="dot" />} />
                  <Bar dataKey="score" radius={[4, 4, 0, 0]} fill="var(--chart-1)" />
                </BarChart>
              </ChartContainer>
            )}
            <p className="mt-3 text-xs text-muted-foreground">{data.history_note}</p>
          </Section>

          <Section title="Where points went" description="Across the whole history.">
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
              <Figure label="Tidy intervals" value={stats.clean_intervals} sub="nothing wasted" />
              <Figure label="Wasteful intervals" value={stats.waste_intervals} sub="drawing in an empty room" />
              <Figure label="Watching since" value={(stats.first_seen ?? "—").slice(0, 10)} tone="muted" />
            </div>
          </Section>
        </TabsContent>

        <TabsContent value="badges" className="mt-4">
          <Section title="Milestones" description="Earned from real measured data, not participation."
            actions={<Chip icon={Award} tone="violet">{data.earned} earned</Chip>}>
            <div className="grid gap-3 sm:grid-cols-2">
              {milestones.map(m => (
                <div key={m.id} className={cn("rounded-lg border p-3",
                  m.earned && "border-primary/30 bg-primary/5")}>
                  <div className="flex items-center gap-2.5">
                    <span className={cn("grid size-8 shrink-0 place-items-center rounded-full",
                      m.earned ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground")}>
                      {m.earned ? <Check className="size-4" /> : <Zap className="size-4" />}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium">{m.label}</p>
                      <p className="truncate text-xs text-muted-foreground">{m.note}</p>
                    </div>
                    {m.earned && <Chip tone="green">earned</Chip>}
                  </div>
                  {!m.earned && (
                    <div className="mt-2.5 space-y-1">
                      <Progress value={m.progress} className="h-1.5" />
                      <p className="text-right font-mono text-[11px] text-muted-foreground">
                        {m.value} / {m.target}
                      </p>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </Section>
        </TabsContent>
      </Tabs>
    </div>
  )
}
