import { useEffect, useState } from "react"
import {
  AirVent, Blinds, Cpu, DoorOpen, Flame, Lightbulb, Pencil, Plug, Plus, Refrigerator,
  Router, Snowflake, Thermometer, Trash2, Tv, WashingMachine, Zap,
} from "lucide-react"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Switch } from "@/components/ui/switch"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog"
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent,
  AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { api, type CatalogItem, type Device, type HomeState } from "@/lib/api"
import { usePoll } from "@/hooks/usePoll"
import { rs, watts } from "@/lib/format"
import { toast } from "sonner"
import { cn } from "@/lib/utils"

const CATEGORIES = [
  { v: "heating", l: "Heating", icon: Flame },
  { v: "cooling", l: "Cooling", icon: Snowflake },
  { v: "lighting", l: "Lighting", icon: Lightbulb },
  { v: "neutral", l: "Appliance", icon: Plug },
]
const catIcon = (c: string) => CATEGORIES.find(x => x.v === c)?.icon ?? Plug

/** Pick a recognisable icon from the device's name, falling back to its category. */
function deviceIcon(name: string, category: string) {
  const n = name.toLowerCase()
  if (/fridge|refriger/.test(n)) return Refrigerator
  if (/tv|telly|television/.test(n)) return Tv
  if (/router|wifi|wi-fi|modem/.test(n)) return Router
  if (/wash|laundry/.test(n)) return WashingMachine
  if (/fan|cooler/.test(n)) return AirVent
  if (/heater|geyser|blanket/.test(n)) return Flame
  if (/light|lamp|bulb/.test(n)) return Lightbulb
  if (/ac|a\/c|aircon/.test(n)) return Snowflake
  if (/curtain|blind/.test(n)) return Blinds
  if (/sensor|board|esp/.test(n)) return Cpu
  if (/socket|plug|outlet/.test(n)) return Plug
  return catIcon(category)
}

const BLANK: Partial<Device> = { name: "", category: "neutral", watts: 0, quantity: 1, essential: false }

export default function Devices() {
  const { data: home, refresh } = usePoll(() => api.home(), [], 5000)
  const [catalog, setCatalog] = useState<CatalogItem[]>([])
  const [roomOpen, setRoomOpen] = useState(false)
  const [roomEdit, setRoomEdit] = useState<{ id?: string; name: string }>({ name: "" })
  const [devOpen, setDevOpen] = useState(false)
  const [dev, setDev] = useState<Partial<Device>>(BLANK)
  const [confirm, setConfirm] = useState<null | { kind: "room" | "device"; id: string; name: string; extra?: string }>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => { api.catalog().then(setCatalog).catch(() => {}) }, [])

  if (!home) return <div className="space-y-4"><Skeleton className="h-9 w-48" /><Skeleton className="h-64" /></div>

  const rooms = home.rooms
  const totalW = home.devices.reduce((s, d) => s + (d.live_w ?? 0), 0)

  async function saveRoom() {
    const name = roomEdit.name.trim()
    if (!name) return toast.error("Give the room a name")
    setBusy(true)
    try {
      if (roomEdit.id) { await api.renameRoom(roomEdit.id, name); toast.success("Room renamed") }
      else { await api.addRoom(name); toast.success(`Added ${name}`) }
      setRoomOpen(false); refresh()
    } catch (e) { toast.error(e instanceof Error ? e.message : "Couldn't save") }
    finally { setBusy(false) }
  }

  async function saveDevice() {
    const name = (dev.name ?? "").trim()
    if (!name) return toast.error("Give the device a name")
    if (!dev.room_id) return toast.error("Choose a room")
    setBusy(true)
    try {
      if (dev.id) { await api.updateDevice(dev.id, dev); toast.success("Saved") }
      else { await api.addDevice(dev); toast.success(`Added ${name}`) }
      setDevOpen(false); refresh()
    } catch (e) { toast.error(e instanceof Error ? e.message : "Couldn't save") }
    finally { setBusy(false) }
  }

  async function doDelete() {
    if (!confirm) return
    setBusy(true)
    try {
      if (confirm.kind === "room") {
        const r = await api.deleteRoom(confirm.id)
        toast.success(`Removed ${confirm.name}` + (r.devices_removed ? ` and ${r.devices_removed} device(s)` : ""))
      } else { await api.deleteDevice(confirm.id); toast.success(`Removed ${confirm.name}`) }
      setConfirm(null); refresh()
    } catch { toast.error("Couldn't remove") }
    finally { setBusy(false) }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight">Rooms &amp; devices</h2>
          <p className="text-sm text-muted-foreground">
            {rooms.length} room{rooms.length === 1 ? "" : "s"} · {home.devices.length} devices · {watts(totalW)} drawing now
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => { setRoomEdit({ name: "" }); setRoomOpen(true) }}>
            <DoorOpen className="size-4" />Add room
          </Button>
          <Button size="sm" onClick={() => { setDev({ ...BLANK, room_id: rooms[0]?.id }); setDevOpen(true) }}>
            <Plus className="size-4" />Add device
          </Button>
        </div>
      </div>

      {!rooms.length && (
        <Card><CardContent className="grid place-items-center gap-3 py-12 text-center">
          <DoorOpen className="size-8 text-muted-foreground" />
          <p className="text-sm text-muted-foreground">No rooms yet. Add one to start organising your devices.</p>
          <Button onClick={() => { setRoomEdit({ name: "" }); setRoomOpen(true) }}><Plus className="size-4" />Add your first room</Button>
        </CardContent></Card>
      )}

      {rooms.map(room => (
        <Card key={room.id}>
          <CardHeader className="flex-row items-center justify-between gap-2 space-y-0">
            <div className="flex items-center gap-2.5">
              <span className="grid size-8 place-items-center rounded-md bg-primary/10 text-primary">
                <DoorOpen className="size-4" />
              </span>
              <div>
                <CardTitle className="text-base">{room.name}</CardTitle>
                <CardDescription>
                  {room.devices.length} device{room.devices.length === 1 ? "" : "s"}
                  {" · "}{watts(room.devices.reduce((s, d) => s + (d.live_w ?? 0), 0))} now
                </CardDescription>
              </div>
            </div>
            <div className="flex gap-1">
              <Button variant="ghost" size="icon" aria-label={`Rename ${room.name}`}
                onClick={() => { setRoomEdit({ id: room.id, name: room.name }); setRoomOpen(true) }}>
                <Pencil className="size-4" />
              </Button>
              <Button variant="ghost" size="icon" aria-label={`Remove ${room.name}`}
                onClick={() => setConfirm({
                  kind: "room", id: room.id, name: room.name,
                  extra: room.devices.length ? `This also removes ${room.devices.length} device(s) in it.` : undefined,
                })}>
                <Trash2 className="size-4" />
              </Button>
            </div>
          </CardHeader>
          <CardContent className="space-y-2">
            {!room.devices.length && <p className="py-3 text-sm text-muted-foreground">Nothing in here yet.</p>}
            {room.devices.map(d => {
              const Icon = deviceIcon(d.name, d.category)
              return (
                <div key={d.id} className="flex items-center gap-3 rounded-lg border p-3 transition-colors hover:bg-muted/50">
                  <span className={cn("grid size-9 shrink-0 place-items-center rounded-md bg-muted",
                    d.metered ? "text-primary" : "text-muted-foreground")}>
                    <Icon className="size-4" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">
                      {d.name}
                      {d.quantity > 1 && <span className="ml-1.5 text-xs text-muted-foreground">×{d.quantity}</span>}
                    </p>
                    <p className="truncate text-xs text-muted-foreground">
                      {CATEGORIES.find(c => c.v === d.category)?.l ?? "Appliance"}
                      {d.watts > 0 && ` · ${d.watts} W nominal`}
                      {d.watts > 0 && ` · ${rs((d.watts * d.quantity) / 1000 * 6)}/h`}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    {d.essential && <Badge variant="secondary" className="hidden text-[10px] sm:inline-flex">essential</Badge>}
                    {d.metered
                      ? <Badge className="gap-1 text-[10px]"><Zap className="size-3" />{watts(d.live_w ?? 0)}</Badge>
                      : d.state
                        ? <Badge variant={d.state === "ON" ? "default" : "secondary"} className="text-[10px]">{d.state}</Badge>
                        : <Badge variant="outline" className="text-[10px]">not metered</Badge>}
                    <Button variant="ghost" size="icon" aria-label={`Edit ${d.name}`}
                      onClick={() => { setDev({ ...d }); setDevOpen(true) }}><Pencil className="size-4" /></Button>
                    <Button variant="ghost" size="icon" aria-label={`Remove ${d.name}`}
                      onClick={() => setConfirm({ kind: "device", id: d.id, name: d.name })}><Trash2 className="size-4" /></Button>
                  </div>
                </div>
              )
            })}
          </CardContent>
        </Card>
      ))}

      {/* room dialog */}
      <Dialog open={roomOpen} onOpenChange={setRoomOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>{roomEdit.id ? "Rename room" : "Add a room"}</DialogTitle>
            <DialogDescription>Rooms group your devices together.</DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor="rn">Room name</Label>
            <Input id="rn" autoFocus value={roomEdit.name} placeholder="e.g. Study"
              onChange={e => setRoomEdit(r => ({ ...r, name: e.target.value }))}
              onKeyDown={e => e.key === "Enter" && saveRoom()} />
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setRoomOpen(false)}>Cancel</Button>
            <Button onClick={saveRoom} disabled={busy}>{roomEdit.id ? "Save" : "Add room"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* device dialog */}
      <Dialog open={devOpen} onOpenChange={setDevOpen}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>{dev.id ? "Edit device" : "Add a device"}</DialogTitle>
            <DialogDescription>
              Nominal wattage is used to estimate cost. The two ESP32 boards report their own readings.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-4">
            {!dev.id && !!catalog.length && (
              <div className="space-y-2">
                <Label>Quick add</Label>
                <Select onValueChange={v => {
                  const a = catalog.find(c => c.name === v)
                  if (a) setDev(d => ({ ...d, name: a.label, category: a.category, watts: a.watts, essential: a.essential }))
                }}>
                  <SelectTrigger><SelectValue placeholder="Pick a common appliance…" /></SelectTrigger>
                  <SelectContent>
                    {catalog.map(a => <SelectItem key={a.name} value={a.name}>{a.label} · {a.watts} W</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
            )}

            <div className="space-y-2">
              <Label htmlFor="dn">Name</Label>
              <Input id="dn" value={dev.name ?? ""} placeholder="e.g. Space heater"
                onChange={e => setDev(d => ({ ...d, name: e.target.value }))} />
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label>Room</Label>
                <Select value={dev.room_id} onValueChange={v => setDev(d => ({ ...d, room_id: v }))}>
                  <SelectTrigger><SelectValue placeholder="Choose a room" /></SelectTrigger>
                  <SelectContent>
                    {rooms.map(r => <SelectItem key={r.id} value={r.id}>{r.name}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label>Type</Label>
                <Select value={dev.category} onValueChange={v => setDev(d => ({ ...d, category: v }))}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {CATEGORIES.map(c => <SelectItem key={c.v} value={c.v}>{c.l}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="w">Watts</Label>
                <Input id="w" type="number" min={0} value={dev.watts ?? 0}
                  onChange={e => setDev(d => ({ ...d, watts: Number(e.target.value) }))} />
              </div>
              <div className="space-y-2">
                <Label htmlFor="q">How many</Label>
                <Input id="q" type="number" min={1} value={dev.quantity ?? 1}
                  onChange={e => setDev(d => ({ ...d, quantity: Number(e.target.value) }))} />
              </div>
            </div>

            <div className="flex items-center justify-between gap-4 rounded-lg border p-3">
              <div>
                <p className="text-sm font-medium">Always needed</p>
                <p className="text-xs text-muted-foreground">Keep it on even when the room's empty, like a fridge.</p>
              </div>
              <Switch checked={!!dev.essential} onCheckedChange={v => setDev(d => ({ ...d, essential: v }))} />
            </div>
          </div>

          <DialogFooter>
            <Button variant="ghost" onClick={() => setDevOpen(false)}>Cancel</Button>
            <Button onClick={saveDevice} disabled={busy}>{dev.id ? "Save changes" : "Add device"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <AlertDialog open={!!confirm} onOpenChange={o => !o && setConfirm(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Remove {confirm?.name}?</AlertDialogTitle>
            <AlertDialogDescription>
              {confirm?.extra ?? "You can add it back at any time."}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Keep it</AlertDialogCancel>
            <AlertDialogAction onClick={doDelete} disabled={busy}>Remove</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
