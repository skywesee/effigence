import { useEffect, useState } from "react"
import { Loader2, Save } from "lucide-react"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { PageHeader, Section } from "@/components/layout/Page"
import { Chip } from "@/components/Chip"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Switch } from "@/components/ui/switch"
import { Skeleton } from "@/components/ui/skeleton"
import { api, type Settings as S } from "@/lib/api"
import { rs } from "@/lib/format"
import { toast } from "sonner"

export default function Settings() {
  const [s, setS] = useState<S | null>(null)
  const [name, setName] = useState("")
  const [tariff, setTariff] = useState("")
  const [tips, setTips] = useState(true)
  const [miles, setMiles] = useState(true)
  const [saving, setSaving] = useState(false)

  function hydrate(v: S) {
    setS(v); setName(v.home_name ?? "")
    setTariff(v.tariff != null ? String(v.tariff) : "")
    setTips(!!v.notify?.tips); setMiles(!!v.notify?.milestones)
  }
  useEffect(() => { api.settings().then(hydrate).catch(() => toast.error("Couldn't load settings")) }, [])

  async function save() {
    if (tariff !== "" && (isNaN(Number(tariff)) || Number(tariff) <= 0)) {
      toast.error("Price per unit must be a number above zero"); return
    }
    setSaving(true)
    try {
      const v = await api.saveSettings({
        home_name: name, tariff, notify: { tips, milestones: miles },
      })
      hydrate(v)
      toast.success(`Saved — now costing at ${rs(v.tariff_effective)} per unit`)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Couldn't save")
    } finally { setSaving(false) }
  }

  if (!s) return <div className="space-y-4"><Skeleton className="h-9 w-48" /><Skeleton className="h-64" /></div>

  const effective = tariff === "" ? s.default_tariff : Number(tariff) || s.default_tariff

  return (
    <div className="max-w-2xl space-y-5">
      <PageHeader title="Settings" description="Changes apply to every figure on the dashboard.">
        <Chip tone="blue">{rs(effective)} per unit</Chip>
      </PageHeader>

      <Tabs defaultValue="home">
        <TabsList>
          <TabsTrigger value="home">Your home</TabsTrigger>
          <TabsTrigger value="pricing">Pricing</TabsTrigger>
          <TabsTrigger value="nudges">Nudges</TabsTrigger>
        </TabsList>

        <TabsContent value="home" className="mt-4 space-y-4">

      <Section title="Name" description="What this home is called across the app.">
          <div className="space-y-2">
            <Label htmlFor="home">Home name</Label>
            <Input id="home" value={name} maxLength={40} onChange={e => setName(e.target.value)} />
          </div>
      </Section>
        </TabsContent>

        <TabsContent value="pricing" className="mt-4 space-y-4">
      <Section title="Price per unit" description="Used to price the energy your sensors measure.">
          <div className="space-y-2">
            <Label htmlFor="tariff">Price per unit (₹ per kWh)</Label>
            <Input id="tariff" type="number" step="0.1" min="0" value={tariff}
              placeholder={String(s.default_tariff)}
              onChange={e => setTariff(e.target.value)} />
            <p className="text-xs text-muted-foreground">
              Leave blank for the default of {rs(s.default_tariff)}. Every cost on the dashboard is
              recalculated at <span className="font-mono font-medium text-foreground">{rs(effective)}</span> per unit,
              including the whole history.
            </p>
          </div>
      </Section>
        </TabsContent>

        <TabsContent value="nudges" className="mt-4 space-y-4">
      <Section title="Nudges" description="When the app should speak up.">
          <div className="space-y-4">
          <div className="flex items-center justify-between gap-4">
            <div><p className="text-sm font-medium">Money-saving tips</p>
              <p className="text-xs text-muted-foreground">Heads-ups when something's worth changing.</p></div>
            <Switch checked={tips} onCheckedChange={setTips} />
          </div>
          <div className="flex items-center justify-between gap-4">
            <div><p className="text-sm font-medium">Milestone cheers</p>
              <p className="text-xs text-muted-foreground">A little celebration when you hit a goal.</p></div>
            <Switch checked={miles} onCheckedChange={setMiles} />
          </div>
          </div>
      </Section>
        </TabsContent>
      </Tabs>

      <div className="flex justify-end gap-2">
        <Button variant="ghost" onClick={() => api.settings().then(hydrate)}>Reset</Button>
        <Button onClick={save} disabled={saving} className="transition-transform active:scale-95">
          {saving ? <Loader2 className="size-4 animate-spin" /> : <Save className="size-4" />}
          Save changes
        </Button>
      </div>
    </div>
  )
}
