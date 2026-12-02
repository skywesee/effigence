import { useEffect, useState } from "react"
import {
  Brain, Check, Droplets, Info, Lightbulb, Save, Snowflake, Sun, Thermometer,
  UserCheck, UserX, Zap,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { PageHeader, Section, Group, Figure } from "@/components/layout/Page"
import { Chip, type ChipTone } from "@/components/Chip"
import { Ago } from "@/components/LiveDot"
import { Empty } from "./Overview"
import { api, type Comfort as C, type QRow } from "@/lib/api"
import { usePoll } from "@/hooks/usePoll"
import { toast } from "sonner"
import { cn } from "@/lib/utils"

const STATE: Record<string, { tone: ChipTone; icon: React.ElementType; label: string }> = {
  cold: { tone: "blue", icon: Snowflake, label: "Cold" },
  comfortable: { tone: "green", icon: Check, label: "Comfortable" },
  warm: { tone: "amber", icon: Sun, label: "Warm" },
}
const T_MIN = 5, T_MAX = 40
const pos = (t: number) => Math.max(0, Math.min(100, ((t - T_MIN) / (T_MAX - T_MIN)) * 100))

export default function Comfort() {
  const { data, refresh } = usePoll(() => api.comfort(), [], 5000)
  const [form, setForm] = useState<C["config"] | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => { if (data && !form) setForm(data.config) }, [data, form])
  if (!data || !form) return <div className="space-y-4"><Skeleton className="h-9 w-56" /><Skeleton className="h-64" /></div>

  const { now, agent, rule } = data
  const st = STATE[data.state]
  const dirty = JSON.stringify(form) !== JSON.stringify(data.config)

  async function save() {
    if (!form) return
    if (form.temp_max_c <= form.temp_min_c) return toast.error("Upper comfort temperature must be above the lower one")
    setBusy(true)
    try {
      const r = await api.saveComfort({ ...form })
      setForm(r.config)
      toast.success("Comfort updated — the switch uses this straight away")
      refresh()
    } catch (e) { toast.error(e instanceof Error ? e.message : "Couldn't save") }
    finally { setBusy(false) }
  }

  return (
    <div className="space-y-5">
      <PageHeader title="Comfort" description={data.note}>
        <Chip icon={st.icon} tone={st.tone}>{st.label}</Chip>
        <Chip icon={now.occupied ? UserCheck : UserX} tone={now.occupied ? "green" : "neutral"}>
          {now.occupied ? "occupied" : "empty"}
        </Chip>
        <Ago iso={now.updated} />
      </PageHeader>

      <Tabs defaultValue="now">
        <TabsList>
          <TabsTrigger value="now">Right now</TabsTrigger>
          <TabsTrigger value="prefs">Preferences</TabsTrigger>
          <TabsTrigger value="learned">What it's learned</TabsTrigger>
        </TabsList>

        {/* ---------------- now ---------------- */}
        <TabsContent value="now" className="mt-4 space-y-4">
          <Section title="Temperature" description={`Your comfort band is ${form.temp_min_c}–${form.temp_max_c} °C.`}>
            <div className="relative mb-6 mt-2 h-9">
              <div className="absolute inset-x-0 top-3.5 h-2 rounded-full bg-gradient-to-r from-blue-500/40 via-emerald-500/40 to-amber-500/40" />
              <div className="absolute top-3 h-3 rounded-full bg-emerald-500/70"
                style={{ left: `${pos(form.temp_min_c)}%`, right: `${100 - pos(form.temp_max_c)}%` }} />
              <div className="absolute top-1 w-0.5 rounded bg-foreground" style={{ left: `${pos(now.temperature)}%`, height: 28 }} />
              <span className="absolute -top-1 -translate-x-1/2 font-mono text-[11px] font-semibold"
                style={{ left: `${pos(now.temperature)}%` }}>{now.temperature.toFixed(1)}°</span>
              <span className="absolute bottom-0 -translate-x-1/2 text-[10px] text-blue-600 dark:text-blue-400"
                style={{ left: `${pos(form.temp_min_c)}%` }}>{form.temp_min_c}°</span>
              <span className="absolute bottom-0 -translate-x-1/2 text-[10px] text-amber-600 dark:text-amber-400"
                style={{ left: `${pos(form.temp_max_c)}%` }}>{form.temp_max_c}°</span>
            </div>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <Figure label="Temperature" value={`${now.temperature.toFixed(1)} °C`} />
              <Figure label="Humidity" value={`${Math.round(now.humidity)} %`}
                sub={data.humid ? `above your ${form.humidity_max}% limit` : "within range"} />
              <Figure label="Light sensor" value={String(now.light)}
                sub={now.light < form.light_on_threshold ? "below the threshold" : "above the threshold"} />
              <Figure label="Light" value={now.light_is_on ? "On" : "Off"} tone="muted" />
            </div>
          </Section>

          <Group cols={2}>
            <Section title="What the light should do" description="The rule the agent is rewarded against.">
              <div className="mb-3 flex flex-wrap gap-1.5">
                <Chip icon={Lightbulb} tone={rule.action === "ON" ? "amber" : "neutral"}>
                  rule says {rule.action}
                </Chip>
                <Chip icon={now.light_is_on ? Lightbulb : undefined} tone={now.light_is_on ? "green" : "neutral"}>
                  actually {now.light_is_on ? "ON" : "OFF"}
                </Chip>
                {rule.action !== (now.light_is_on ? "ON" : "OFF") && (
                  <Chip tone="violet" icon={Brain}>agent exploring</Chip>
                )}
              </div>
              <p className="text-sm text-muted-foreground">{rule.why}.</p>
              <p className="mt-2 text-xs text-muted-foreground">
                Below <span className="font-mono">{form.light_on_threshold}</span> on the light sensor
                with someone in the room, the light comes on.
              </p>
            </Section>

            <Section title="What the agent prefers here"
              description={`Learned for this exact situation (${now.occupied ? "occupied" : "empty"}, light bin ${now.light_bin}).`}>
              {!agent.current.known ? <Empty note="It hasn't seen this situation yet." /> : (
                <>
                  <div className="mb-3 flex flex-wrap gap-1.5">
                    <Chip tone={agent.current.prefers === "ON" ? "amber" : "neutral"} icon={Lightbulb}>
                      prefers {agent.current.prefers}
                    </Chip>
                    <Chip tone={agent.current.confidence === "high" ? "green"
                      : agent.current.confidence === "medium" ? "amber" : "neutral"}>
                      {agent.current.confidence} confidence
                    </Chip>
                  </div>
                  <div className="grid grid-cols-2 gap-4">
                    <Figure label="Q value, off" value={agent.current.q_off?.toFixed(2) ?? "—"} />
                    <Figure label="Q value, on" value={agent.current.q_on?.toFixed(2) ?? "—"} />
                  </div>
                </>
              )}
            </Section>
          </Group>
        </TabsContent>

        {/* ---------------- preferences ---------------- */}
        <TabsContent value="prefs" className="mt-4 space-y-4">
          <Section title="Light"
            description="This one changes behaviour: the smart switch reads it straight away."
            actions={<Chip tone="green" icon={Zap}>controls the switch</Chip>}>
            <div className="max-w-sm space-y-2">
              <Label htmlFor="lt">Turn the light on below (0–4095)</Label>
              <Input id="lt" type="number" min={0} max={4095} value={form.light_on_threshold}
                onChange={e => setForm({ ...form, light_on_threshold: Number(e.target.value) })} />
              <p className="text-xs text-muted-foreground">
                The sensor currently reads <span className="font-mono">{now.light}</span>, so with someone
                in the room the light would be{" "}
                <span className="font-medium text-foreground">
                  {now.light < form.light_on_threshold ? "ON" : "OFF"}
                </span>.
              </p>
            </div>
          </Section>

          <Section title="Temperature and humidity"
            description="Comfort targets used to judge the room."
            actions={
              <Tooltip>
                <TooltipTrigger asChild>
                  <span><Chip tone="neutral" icon={Info}>readout only</Chip></span>
                </TooltipTrigger>
                <TooltipContent className="max-w-xs">
                  Nothing in the current firmware heats or cools, so these set what counts as
                  comfortable on this screen. They do not switch anything on.
                </TooltipContent>
              </Tooltip>
            }>
            <div className="grid max-w-xl gap-4 sm:grid-cols-3">
              <div className="space-y-2">
                <Label htmlFor="tmin">Too cold below (°C)</Label>
                <Input id="tmin" type="number" step="0.5" value={form.temp_min_c}
                  onChange={e => setForm({ ...form, temp_min_c: Number(e.target.value) })} />
              </div>
              <div className="space-y-2">
                <Label htmlFor="tmax">Too warm above (°C)</Label>
                <Input id="tmax" type="number" step="0.5" value={form.temp_max_c}
                  onChange={e => setForm({ ...form, temp_max_c: Number(e.target.value) })} />
              </div>
              <div className="space-y-2">
                <Label htmlFor="hmax">Humid above (%)</Label>
                <Input id="hmax" type="number" min={0} max={100} value={form.humidity_max}
                  onChange={e => setForm({ ...form, humidity_max: Number(e.target.value) })} />
              </div>
            </div>
          </Section>

          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setForm(data.config)} disabled={!dirty}>Reset</Button>
            <Button onClick={save} disabled={busy || !dirty}><Save className="size-4" />Save comfort</Button>
          </div>
        </TabsContent>

        {/* ---------------- learned ---------------- */}
        <TabsContent value="learned" className="mt-4 space-y-4">
          <Section title="The agent's policy"
            description="What it has learned to do in each situation, from its Q-table."
            actions={<Chip tone="violet" icon={Brain}>
              {agent.states_seen} of {agent.states_total} situations seen
            </Chip>}>
            <div className="grid gap-4 sm:grid-cols-2">
              {[1, 0].map(m => (
                <div key={m} className="space-y-2">
                  <p className="flex items-center gap-1.5 text-sm font-medium">
                    {m ? <UserCheck className="size-4" /> : <UserX className="size-4" />}
                    {m ? "Someone in the room" : "Room empty"}
                  </p>
                  <div className="space-y-1">
                    {agent.learned.filter(r => r.motion === m).map(r => (
                      <QBar key={r.bin} row={r} binSize={data.light_bin_size}
                        current={now.occupied === !!m && now.light_bin === r.bin} />
                    ))}
                  </div>
                </div>
              ))}
            </div>
            <p className="mt-4 text-xs text-muted-foreground">
              Light bins are groups of {data.light_bin_size} on the sensor. A bar fills toward the action
              the agent prefers; grey means it has never been in that situation.
            </p>
          </Section>
        </TabsContent>
      </Tabs>
    </div>
  )
}

function QBar({ row, binSize, current }: { row: QRow; binSize: number; current: boolean }) {
  const lo = row.bin * binSize
  const label = row.bin >= 8 ? `${lo}+` : `${lo}–${lo + binSize - 1}`
  if (!row.known) {
    return (
      <div className={cn("flex items-center gap-2 rounded-md px-2 py-1 text-xs", current && "bg-primary/5")}>
        <span className="w-20 shrink-0 font-mono text-muted-foreground">{label}</span>
        <div className="h-1.5 flex-1 rounded-full bg-muted" />
        <span className="w-12 shrink-0 text-right text-muted-foreground">never</span>
      </div>
    )
  }
  const on = row.prefers === "ON"
  const total = Math.abs(row.q_on ?? 0) + Math.abs(row.q_off ?? 0) || 1
  const pct = (Math.abs((on ? row.q_on : row.q_off) ?? 0) / total) * 100
  return (
    <div className={cn("flex items-center gap-2 rounded-md px-2 py-1 text-xs", current && "bg-primary/5 ring-1 ring-primary/20")}>
      <span className="w-20 shrink-0 font-mono text-muted-foreground">{label}</span>
      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
        <div className={cn("h-full rounded-full", on ? "bg-amber-500" : "bg-muted-foreground/50")}
          style={{ width: `${pct}%` }} />
      </div>
      <span className={cn("w-12 shrink-0 text-right font-medium", on ? "text-amber-600 dark:text-amber-400" : "text-muted-foreground")}>
        {row.prefers}
      </span>
    </div>
  )
}
